from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from . import common as C
from .grpo import (SMOKE_STEPS, CKPT_EVERY, adapter_rank, arm_cfg, clean_completion, dataset_sha, export_and_loadtest, gate_run,
                   read_rows, write_candidate)
from .rank_guard import check_rank
from .reward import needs_change, reward as reward_fn
from .reward_audit import Auditor, AUDIT_EVERY

FEEDBACK = ("\nFeedback: the reader fixed an earlier version of this clause by hand. Their fix: {fix}\n"
            "Rewrite the NEW source clause the way that fix shows they want.")


def fix_rows(rows: list[dict]) -> list[dict]:
    return [r for r in rows if needs_change(r["src"], r.get("fix"))]


def min_fix_edits(cfg: dict) -> int:
    return int((cfg.get("recipe") or {}).get("min_fix_edits") or 50)


def student_user(item: dict) -> str:
    from eval import baseline as B
    return B.rw_user_message({"src": item["src"], "prev": item.get("prev") or ""})


def teacher_user(item: dict) -> str:
    return student_user(item) + FEEDBACK.format(fix=item["fix"])


def distill_loss(student_logits, teacher_logits, mask):
    import torch
    lt = torch.log_softmax(teacher_logits.float(), -1)
    ls = torch.log_softmax(student_logits.float(), -1)
    kl = (lt.exp() * (lt - ls)).sum(-1)
    m = mask.float()
    return (kl * m).sum() / m.sum().clamp(min=1.0)


def sd_engine(rows: list[dict], out_dir: Path, hp: dict, sft_adapter: Path, steps: int, rank: int, auditor: Auditor,
              deadline_ts: float | None, tc: dict) -> dict:
    C.add_paths()
    import unsloth  # noqa: F401
    from unsloth import FastLanguageModel
    import torch
    from transformers import get_cosine_schedule_with_warmup
    from eval import baseline as B

    g = B.grader()
    model, tok = FastLanguageModel.from_pretrained(str(sft_adapter), max_seq_length=tc["max_len"], load_in_4bit=True, dtype=None)
    FastLanguageModel.for_training(model)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    lr = hp.get("learning_rate")
    if lr is None:
        from coachlab import train as CT
        lr = CT.arm_lr(tc, "sft")
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=lr)
    sch = get_cosine_schedule_with_warmup(opt, max(1, int(0.05 * steps)), steps)
    accum = int(tc["grad_accum"])
    dev = model.device

    def ids_of(user):
        msgs = [{"role": "system", "content": g["prompt"]}, {"role": "user", "content": user}]
        return tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt").to(dev)

    def sample(it):
        p = ids_of(student_user(it))
        with torch.no_grad():
            o = model.generate(p, max_new_tokens=int(len(it["src"].split()) * 2.4) + 12, do_sample=True, temperature=1.0, top_p=1.0)
        return o[0][p.shape[1]:]

    def greedy(items):
        outs = []
        for it in items:
            p = ids_of(student_user(it))
            with torch.no_grad():
                o = model.generate(p, max_new_tokens=int(len(it["src"].split()) * 2.4) + 12, do_sample=False)
            outs.append(clean_completion(tok.decode(o[0][p.shape[1]:], skip_special_tokens=True)))
        return outs

    t_steps, losses, done, stopped = [], [], 0, False
    for step in range(1, steps + 1):
        t = time.time()
        step_loss = 0.0
        for k in range(accum):
            it = rows[((step - 1) * accum + k) % len(rows)]
            y = sample(it)
            if y.numel() == 0:
                continue
            ps, pt = ids_of(student_user(it)), ids_of(teacher_user(it))
            n = y.numel()
            with torch.no_grad():
                lt = model(torch.cat([pt, y[None]], 1)).logits[:, pt.shape[1] - 1:-1]
            ls = model(torch.cat([ps, y[None]], 1)).logits[:, ps.shape[1] - 1:-1]
            loss = distill_loss(ls, lt, torch.ones(1, n, device=dev)) / accum
            loss.backward()
            step_loss += float(loss)
        torch.nn.utils.clip_grad_norm_(params, 1.0)
        opt.step()
        sch.step()
        opt.zero_grad(set_to_none=True)
        losses.append(step_loss)
        t_steps.append(time.time() - t)
        done = step
        auditor.at_step(step, greedy)
        if step % CKPT_EVERY == 0:
            model.save_pretrained(str(Path(out_dir) / "ckpt"))
        if auditor.stopped or (deadline_ts and time.time() > deadline_ts):
            stopped = bool(auditor.stopped)
            break
    adir = Path(out_dir) / "adapter"
    model.save_pretrained(str(adir))
    tok.save_pretrained(str(adir))
    items = auditor.items
    outs = greedy(items)
    rw = [reward_fn(i["src"], o, i.get("fix")) for i, o in zip(items, outs)]
    ab = [{"id": f"sd{j}", "src": i["src"], "out": o, "fix": i.get("fix")} for j, (i, o) in enumerate(zip(items, outs))]
    return {"steps_done": done, "adapter": str(adir), "reward_first": None, "reward_last": rw[-1] if rw else None,
            "reward_mean": sum(rw) / len(rw) if rw else None, "step_s_mean": sum(t_steps) / len(t_steps) if t_steps else None,
            "train_loss": losses[-1] if losses else None, "peak_vram_mb": round(torch.cuda.max_memory_allocated() / 2 ** 20),
            "stopped_by_audit": stopped, "ab": ab}


def run(rows: list[dict], out_dir: Path, sft_adapter: Path, cfg: dict, smoke: bool = False, seed: int = 7, engine=sd_engine,
        tc: dict | None = None, deadline_ts: float | None = None, clock=time.time, exporter=export_and_loadtest, scorer=None) -> dict:
    out_dir = Path(out_dir)
    rank_cfg = check_rank(cfg.get("lora_rank", 16), "R4")
    fx = fix_rows(rows)
    need = min_fix_edits(cfg)
    if len(fx) < need:
        rec = {"arm": "R4", "status": "SKIPPED: data", "fix_rows": len(fx), "min_fix_edits": need, "rows": len(rows),
               "results_entry": "SKIPPED: data"}
        write_candidate(out_dir, rec)
        return rec
    rank_ad = check_rank(adapter_rank(sft_adapter), "R4")
    steps = SMOKE_STEPS if smoke else int(cfg.get("max_steps") or (tc or {}).get("max_steps") or 0)
    if steps <= 0:
        raise ValueError("no max_steps for R4 (arms.toml or coach [train]): refused")
    hp = {"learning_rate": cfg.get("learning_rate")}
    aud = Auditor([{"src": r["src"], "fix": r.get("fix"), "prev": r.get("prev")} for r in fx], out_dir / "audit.jsonl",
                  every=1 if smoke else AUDIT_EVERY, scorer=scorer)
    t0 = clock()
    r = engine(fx, out_dir, hp, Path(sft_adapter), steps, rank_ad, aud, deadline_ts, tc or {})
    minutes = round((clock() - t0) / 60, 2)
    rec = {"arm": "R4", "status": "ABORTED: reward hack audit" if r.get("stopped_by_audit") else "ok", "smoke": smoke, "seed": seed,
           "rank": rank_ad, "rank_cfg": rank_cfg, "rows": len(rows), "fix_rows": len(fx), "dataset_sha256": dataset_sha(fx),
           "steps_planned": steps, "gpu_minutes": minutes, "audit_every": aud.every,
           "audit_hack_rates": [h["hack_rate"] for h in aud.history], "promotable": True,
           **{k: r.get(k) for k in ("steps_done", "adapter", "reward_first", "reward_last", "reward_mean", "step_s_mean", "train_loss",
                                    "peak_vram_mb")}}
    if r.get("adapter"):
        rec.update(exporter(Path(r["adapter"]), out_dir, (tc or {}).get("base_model")))
    write_candidate(out_dir, rec, r.get("ab"))
    return rec


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="PC only: R4 self-distillation")
    ap.add_argument("--rows", required=True)
    ap.add_argument("--sft-adapter", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--smoke", action="store_true", help="10 steps")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--deadline", help="HH:MM")
    a = ap.parse_args(argv)
    why = gate_run("R4", a.smoke, C.now())
    if why:
        print(why)
        return 0 if why.startswith("SKIPPED") else 2
    from .train_cycle import load_train_cfg
    tc = load_train_cfg()
    dl = C.parse_deadline(a.deadline)
    rec = run(read_rows(Path(a.rows)), Path(a.out), Path(a.sft_adapter), arm_cfg("R4"), a.smoke, a.seed, tc=tc,
              deadline_ts=dl.timestamp() if dl else None,
              exporter=lambda ad, od, base: export_and_loadtest(ad, od, base, run=lambda c: subprocess.run(c, capture_output=True), load_test=None))
    print(json.dumps({k: rec.get(k) for k in ("arm", "status", "fix_rows", "steps_done", "gpu_minutes", "step_s_mean", "gguf")}))
    return 0 if rec["status"] in ("ok", "SKIPPED: data") else 3


if __name__ == "__main__":
    sys.exit(main())
