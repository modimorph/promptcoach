from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np


def rewrite_token_mask(prompt_len: int, total_len: int) -> list[bool]:
    return [i >= prompt_len for i in range(total_len)]


def pool(hidden: np.ndarray, mask: list[bool]) -> np.ndarray:
    m = np.asarray(mask, dtype=bool)
    if not m.any():
        raise ValueError("no rewrite tokens")
    return hidden[:, m, :].mean(axis=1)


def mean_diff(pos: np.ndarray, neg: np.ndarray) -> np.ndarray:
    if pos.shape != neg.shape or pos.ndim != 3 or len(pos) == 0:
        raise ValueError(f"bad shapes {pos.shape} {neg.shape}")
    return (pos - neg).mean(axis=0)


def sign_check(direction: np.ndarray, pos: np.ndarray, neg: np.ndarray, min_frac: float = 0.7) -> dict:
    d = direction / (np.linalg.norm(direction, axis=1, keepdims=True) + 1e-9)
    proj = np.einsum("nld,ld->nl", pos - neg, d)
    frac = (proj > 0).mean(axis=0)
    med = float(np.median(frac))
    return {"n": int(len(pos)), "median_frac": round(med, 3), "min_layer_frac": round(float(frac.min()), 3),
            "layers_ok": int((frac >= min_frac).sum()), "layers": int(len(frac)), "sign_ok": med >= min_frac}


def export_gguf(direction: np.ndarray, path: Path, model_hint: str = "qwen35", layers: list[int] | None = None) -> int:
    import gguf
    path = Path(path)
    idx = list(range(direction.shape[0])) if layers is None else layers
    w = gguf.GGUFWriter(str(path), "controlvector")
    w.add_string("controlvector.model_hint", model_hint)
    w.add_uint32("controlvector.layer_count", len(idx))
    for l in idx:
        w.add_tensor(f"direction.{l + 1}", direction[l].astype(np.float32))
    w.write_header_to_file()
    w.write_kv_data_to_file()
    w.write_tensors_to_file()
    w.close()
    return path.stat().st_size


def cvector_cmd(model: str, pos_file: str, neg_file: str, out: str, binary: str = "llama-cvector-generator") -> list[str]:
    return [binary, "-m", model, "--positive-file", pos_file, "--negative-file", neg_file, "-o", out, "--method", "mean"]


def extract(model_dir: str, pairs: list[dict], system: str, layers: list[int] | None = None) -> tuple[np.ndarray, np.ndarray]:
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    tok = AutoTokenizer.from_pretrained(model_dir)
    model = AutoModelForCausalLM.from_pretrained(model_dir, torch_dtype=torch.bfloat16, device_map="cuda").eval()

    def one(inp: str, comp: str) -> np.ndarray:
        prompt = tok.apply_chat_template([{"role": "system", "content": system}, {"role": "user", "content": inp}],
                                         tokenize=False, add_generation_prompt=True)
        p_ids = tok(prompt, add_special_tokens=False)["input_ids"]
        ids = tok(prompt + comp, add_special_tokens=False, return_tensors="pt")["input_ids"].to(model.device)
        with torch.no_grad():
            hs = model(ids, output_hidden_states=True).hidden_states[1:]
        h = torch.stack([x[0].float().cpu() for x in hs]).numpy()
        if layers is not None:
            h = h[layers]
        return pool(h, rewrite_token_mask(len(p_ids), ids.shape[1]))

    pos = np.stack([one(p["input"], p["pos"]) for p in pairs])
    neg = np.stack([one(p["input"], p["neg"]) for p in pairs])
    return pos, neg


def run(train_acts: tuple[np.ndarray, np.ndarray], held_acts: tuple[np.ndarray, np.ndarray], out: Path, model_hint: str) -> dict:
    d = mean_diff(*train_acts)
    sc = sign_check(d, *held_acts)
    res = {"sign": sc, "layers": int(d.shape[0]), "dim": int(d.shape[1]), "gguf": None, "gguf_bytes": None}
    if sc["sign_ok"]:
        res["gguf"] = str(out)
        res["gguf_bytes"] = export_gguf(d, out, model_hint)
    return res


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="PC only: extract activations, mean-diff, sign check, GGUF")
    ap.add_argument("--model-dir", required=True)
    ap.add_argument("--pairs-dir", required=True)
    ap.add_argument("--system", required=True, help="the rewriter system prompt file")
    ap.add_argument("--out", required=True)
    ap.add_argument("--hint", default="qwen35")
    a = ap.parse_args(argv)
    rd = lambda n: [json.loads(l) for l in (Path(a.pairs_dir) / n).read_text(encoding="utf-8").splitlines() if l.strip()]
    sysm = Path(a.system).read_text(encoding="utf-8").strip()
    res = run(extract(a.model_dir, rd("pairs_train.jsonl"), sysm), extract(a.model_dir, rd("pairs_heldout.jsonl"), sysm),
              Path(a.out), a.hint)
    print(json.dumps(res))
    return 0 if res["sign"]["sign_ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
