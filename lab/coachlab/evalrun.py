from __future__ import annotations

import gc
import json
import re
import warnings
from pathlib import Path

from .datasets import prompt_msgs, rewrite_system
from .train import load_base_model, render_prompt

MIN_LOGIT_DELTA = 1e-3


class AdapterLoadError(RuntimeError):
    pass


def _log(msg: str):
    print(f"evalrun: {msg}", flush=True)


def _with_name(k: str, name: str) -> str:
    return re.sub(r"\.(lora_[A-Za-z_]+)\.(weight|bias)$", rf".\1.{name}.\2", k)


def adapter_key_diff(file_keys, model_keys, name: str) -> dict:
    want = {_with_name(k, name) for k in file_keys if ".lora_" in k}
    pat = re.compile(rf"\.lora_[A-Za-z_]+\.{re.escape(name)}\.(weight|bias)$")
    have = {k for k in model_keys if pat.search(k)}
    return {"file": len(want), "loaded": len(want & have), "missing": sorted(have - want), "unexpected": sorted(want - have)}


def require_keys_loaded(diff: dict, name: str):
    if diff["file"] == 0 or diff["missing"] or diff["unexpected"]:
        raise AdapterLoadError(f"adapter {name}: {len(diff['missing'])} missing, {len(diff['unexpected'])} unexpected of "
                               f"{diff['file']} keys (first missing {diff['missing'][:2]}, first unexpected {diff['unexpected'][:2]}): "
                               f"base class or key layout differs from training; refusing to evaluate")


def require_outputs_differ(a: list[str], b: list[str], what: str = "challenger vs champion") -> int:
    n = sum(x != y for x, y in zip(a, b))
    if a and n == 0:
        raise AdapterLoadError(f"{what}: identical on {len(a)}/{len(a)} items; the adapter had no effect, refusing to gate")
    return n


def _adapter_file_keys(adir: str) -> list[str]:
    from safetensors import safe_open
    p = Path(adir) / "adapter_model.safetensors"
    if p.exists():
        with safe_open(str(p), "pt") as f:
            return list(f.keys())
    import torch
    return list(torch.load(Path(adir) / "adapter_model.bin", map_location="cpu").keys())


class Gen:
    def __init__(self, base: str, adapters: dict[str, str | None]):
        import torch
        from transformers import AutoTokenizer
        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(base)
        self.tok.padding_side = "left"
        if self.tok.pad_token is None:
            self.tok.pad_token = self.tok.eos_token
        model = load_base_model(base)
        _log(f"base class {type(model).__name__}")
        self.names = {}
        real = {k: v for k, v in adapters.items() if v}
        if real:
            from peft import PeftModel
            first = next(iter(real))
            with warnings.catch_warnings():
                warnings.filterwarnings("error", message=".*(missing|unexpected) adapter keys.*")
                model = PeftModel.from_pretrained(model, real[first], adapter_name=first)
                for k, v in list(real.items())[1:]:
                    model.load_adapter(v, adapter_name=k)
            mk = list(model.state_dict().keys())
            for k, v in real.items():
                d = adapter_key_diff(_adapter_file_keys(v), mk, k)
                _log(f"adapter {k}: {d['loaded']}/{d['file']} keys loaded, missing={len(d['missing'])}, unexpected={len(d['unexpected'])}")
                require_keys_loaded(d, k)
        self.model = model.eval()
        self.adapters = adapters
        for k in real:
            self.require_effect(k)

    def require_effect(self, who: str, text: str = "i has went to the store yesterday and buyed three apple."):
        p = render_prompt(self.tok, prompt_msgs(text, rewrite_system()))
        ids = self.tok(p, return_tensors="pt", add_special_tokens=False)["input_ids"].to("cuda")
        with self.torch.no_grad():
            self.model.set_adapter(who)
            on = self.model(ids).logits[0, -1].float()
            with self.model.disable_adapter():
                off = self.model(ids).logits[0, -1].float()
        delta = float((on - off).abs().max())
        _log(f"adapter {who}: max |logit delta| vs base = {delta:.4f}")
        if not delta > MIN_LOGIT_DELTA:
            raise AdapterLoadError(f"adapter {who}: logits equal the base (max delta {delta:.2e}); refusing to evaluate")

    def close(self):
        self.model = None
        gc.collect()
        self.torch.cuda.empty_cache()
        _log(f"freed: cuda reserved {self.torch.cuda.memory_reserved() / 2**20:.0f} MiB, allocated {self.torch.cuda.memory_allocated() / 2**20:.0f} MiB")

    def _ctx(self, who: str):
        import contextlib
        if self.adapters.get(who):
            self.model.set_adapter(who)
            return contextlib.nullcontext()
        return self.model.disable_adapter() if hasattr(self.model, "disable_adapter") else contextlib.nullcontext()

    def generate(self, who: str, inputs: list[str], system: str, bs: int = 16, max_new: int = 512, check=None) -> list[str]:
        outs = []
        with self._ctx(who), self.torch.no_grad():
            for i in range(0, len(inputs), bs):
                if check:
                    check()
                chunk = inputs[i:i + bs]
                prompts = [render_prompt(self.tok, prompt_msgs(x, system)) for x in chunk]
                enc = self.tok(prompts, return_tensors="pt", padding=True, add_special_tokens=False).to("cuda")
                mx = min(max_new, int(enc["input_ids"].shape[1] * 1.5) + 32)
                gen = self.model.generate(**enc, max_new_tokens=mx, do_sample=False, pad_token_id=self.tok.pad_token_id)
                for row in gen[:, enc["input_ids"].shape[1]:]:
                    outs.append(self.tok.decode(row, skip_special_tokens=True).strip())
        return outs

    def logprob(self, who: str, pairs: list[tuple[str, str]], system: str, check=None) -> list[float]:
        out = []
        with self._ctx(who), self.torch.no_grad():
            for orig, rw in pairs:
                if check:
                    check()
                p = render_prompt(self.tok, prompt_msgs(orig, system))
                ids_p = self.tok(p, add_special_tokens=False)["input_ids"]
                ids_c = self.tok(rw, add_special_tokens=False)["input_ids"]
                if not ids_c:
                    out.append(0.0)
                    continue
                ids = self.torch.tensor([ids_p + ids_c], device="cuda")
                logits = self.model(ids).logits[0, len(ids_p) - 1:-1].float()
                lp = self.torch.log_softmax(logits, -1).gather(1, ids[0, len(ids_p):, None])[:, 0]
                out.append(float(lp.mean()))
        return out


def run(base: str, champ_adapter: str | None, chall_adapter: str, golden: list[dict], heldout: list[dict], out: Path,
        check=None) -> dict:
    system = rewrite_system()
    g = Gen(base, {"champ": champ_adapter, "chall": chall_adapter})
    try:
        inputs = [x["input"] for x in golden]
        co, ho = g.generate("champ", inputs, system, check=check), g.generate("chall", inputs, system, check=check)
        n_diff = require_outputs_differ(co, ho) if chall_adapter else 0
        _log(f"challenger differs from champion on {n_diff}/{len(co)} golden items")
        gold = [{**x, "champ_out": a, "chall_out": b} for x, a, b in zip(golden, co, ho)]
        pairs = [(h["original"], h["rewrite"]) for h in heldout]
        cs, hs = (g.logprob("champ", pairs, system, check=check), g.logprob("chall", pairs, system, check=check)) if pairs else ([], [])
        held = [{"id": h["id"], "label": h["label"], "champ_score": a, "chall_score": b} for h, a, b in zip(heldout, cs, hs)]
    finally:
        if hasattr(g, "close"):
            g.close()
        del g
    res = {"golden": gold, "heldout": held}
    Path(out).write_text(json.dumps(res, ensure_ascii=False))
    return {"golden": len(gold), "heldout": len(held), "chall_differs": n_diff}
