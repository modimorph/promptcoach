import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

from . import audio as A, store
from .textnorm import norm_words

TARGET_RE = r".*language_model.*\.(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj)$"
ENC_RE = r".*audio_tower.*\.(q_proj|k_proj|v_proj|out_proj|fc1|fc2)$"
TARGETS = {"decoder": TARGET_RE, "encoder+decoder": rf"(?:{TARGET_RE})|(?:{ENC_RE})"}


def self_targets(asr, rows: list[dict], cache: Path, upper: bool = False, log=print) -> list[dict]:
    have = {x["key"]: x for x in store.read_jsonl(cache)}
    out = []
    for i, r in enumerate(rows):
        if r["key"] not in have:
            hyp = asr.transcribe_file(r["audio"], language="English")
            have[r["key"]] = {"key": r["key"], "hyp": hyp}
            store.append_jsonl(cache, have[r["key"]])
        hyp = have[r["key"]]["hyp"]
        if norm_words(hyp) == norm_words(r["text"]):
            out.append({**r, "target": hyp.upper() if upper else hyp})
        if (i + 1) % 50 == 0:
            log(f"  self-targets {i + 1}/{len(rows)}, kept {len(out)}")
    return out


def lora_report(model) -> dict:
    n_mod = n_zero_b = 0
    for name, mod in model.named_modules():
        if hasattr(mod, "lora_A") and "default" in getattr(mod, "lora_A", {}):
            n_mod += 1
            if float(mod.lora_B["default"].weight.abs().sum()) == 0.0:
                n_zero_b += 1
    return {"lora_modules": n_mod, "zero_B": n_zero_b}


def train(a) -> dict:
    import torch
    from peft import LoraConfig, get_peft_model, PeftModel
    from .hfasr import HFASR
    random.seed(a.seed); torch.manual_seed(a.seed)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    asr = HFASR(a.hf_path, device=a.device, dtype=a.dtype)
    new = store.read_jsonl(Path(a.new)) if a.new else []
    rep = store.read_jsonl(Path(a.replay)) if a.replay else []
    if a.canary:
        new = self_targets(asr, new, out / "selftargets-new.jsonl", upper=True)
    else:
        for r in new:
            r["target"] = r.get("target") or r["text"]
    rep = self_targets(asr, rep, out / "selftargets-replay.jsonl") if rep else []
    words = [l.strip() for l in Path(a.context_file).read_text().split(",")] if a.context_file else []
    model = asr.model
    model.requires_grad_(False)
    cfg = LoraConfig(r=a.rank, lora_alpha=a.alpha, lora_dropout=0.05, target_modules=TARGETS[a.targets], bias="none")
    model = get_peft_model(model, cfg)
    pre = lora_report(model)
    if a.targets == "encoder+decoder":
        n_enc = sum(1 for n, m in model.named_modules() if "audio_tower" in n and hasattr(m, "lora_A"))
        pre["lora_encoder_modules"] = n_enc
        if n_enc == 0:
            raise RuntimeError("targets=encoder+decoder but no audio_tower module got a LoRA: fix ENC_RE")
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=a.lr, weight_decay=0.0)
    sched = torch.optim.lr_scheduler.LambdaLR(opt, lambda s: min(1.0, (s + 1) / 10) * max(0.0, 1 - s / a.steps))
    model.train()
    wav_cache, log, t0 = {}, [], time.time()
    pool_new, pool_rep = list(new), list(rep)
    for step in range(a.steps):
        opt.zero_grad()
        tot = 0.0
        for _ in range(a.accum):
            use_rep = pool_rep and (not pool_new or random.random() < a.ratio / (1 + a.ratio))
            r = random.choice(pool_rep if use_rep else pool_new)
            if r["key"] not in wav_cache:
                wav_cache[r["key"]] = A.load(r["audio"])
            ctx = None
            if words and random.random() < a.context_share:
                k = random.choice((20, 50, 100)); ctx = ", ".join(words[:k])
            b = asr.build(wav_cache[r["key"]], r["target"], "English", ctx)
            b = {k: (v.to(asr.device) if hasattr(v, "to") else v) for k, v in b.items()}
            with torch.autocast(a.device.split(":")[0], dtype=torch.bfloat16, enabled=a.device.startswith("cuda")):
                loss = model(**b).loss / a.accum
            loss.backward(); tot += float(loss)
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        opt.step(); sched.step()
        log.append({"step": step + 1, "loss": round(tot, 4)})
        if (step + 1) % 10 == 0:
            print(f"step {step + 1}/{a.steps} loss {tot:.4f} ({time.time() - t0:.0f} s)", flush=True)
    model.save_pretrained(out / "adapter")
    import shutil
    from safetensors.torch import load_file, save_file
    (out / "adapter-bf16").mkdir(exist_ok=True)
    save_file({k: v.to(torch.bfloat16) for k, v in load_file(str(out / "adapter/adapter_model.safetensors")).items()},
              str(out / "adapter-bf16/adapter_model.safetensors"))
    shutil.copy(out / "adapter/adapter_config.json", out / "adapter-bf16/adapter_config.json")
    mem = torch.cuda.max_memory_allocated() / 2**30 if a.device.startswith("cuda") else 0.0
    del model, asr, opt
    if a.device.startswith("cuda"):
        torch.cuda.empty_cache()
    fresh = HFASR(a.hf_path, device=a.device, dtype=a.dtype)
    re = PeftModel.from_pretrained(fresh.model, str(out / "adapter"))
    post = lora_report(re)
    first, last = log[0]["loss"], sum(x["loss"] for x in log[-10:]) / min(10, len(log))
    res = {"steps": a.steps, "rows_new": len(new), "rows_replay": len(rep), "ratio": a.ratio, "rank": a.rank,
           "alpha": a.alpha, "lr": a.lr, "canary": a.canary, "targets": a.targets, "loss_first": first, "loss_last10": round(last, 4),
           "loss_fell": last < first, "lora_before": pre, "lora_reloaded": post,
           "keys_ok": post["lora_modules"] == pre["lora_modules"] > 0 and post["zero_B"] == 0,
           "max_vram_gb": round(mem, 2), "secs": round(time.time() - t0, 1)}
    store.write_json(out / "train.json", {**res, "log": log})
    print(json.dumps(res, indent=1))
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--hf-path", default=None)
    ap.add_argument("--new", help="manifest of new (personal) rows {key,audio,text}")
    ap.add_argument("--replay", help="manifest of public replay rows")
    ap.add_argument("--ratio", type=float, default=3.0, help="replay per new row (1:3 = 3)")
    ap.add_argument("--canary", action="store_true", help="B6 plumbing proof: upper-case targets")
    ap.add_argument("--context-file", help="comma-separated word list for the context share")
    ap.add_argument("--context-share", type=float, default=0.5)
    ap.add_argument("--targets", choices=sorted(TARGETS), default="decoder", help="LoRA targets (A3 = encoder+decoder)")
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--alpha", type=int, default=32)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--steps", type=int, default=50)
    ap.add_argument("--accum", type=int, default=4)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--dtype", default="bfloat16", help="float32 for a CPU smoke test")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if a.hf_path is None:
        from .hfasr import DEFAULT_PATH
        a.hf_path = DEFAULT_PATH
    res = train(a)
    return 0 if res["keys_ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
