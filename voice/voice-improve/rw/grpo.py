from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import inspect
import json
import subprocess
import sys
import time
from pathlib import Path

from . import common as C
from .rank_guard import check_rank
from .reward import reward as reward_fn, needs_change
from .reward_audit import Auditor, AUDIT_EVERY

ARMS = C.ROOT / "queue" / "arms.toml"
SCHEDULE = C.ROOT / "queue" / "arms_schedule.toml"
WINDOW_BLOCKED = (dt.time(19, 0), dt.time(23, 30))
HYPER_KEYS = ("group_size", "kl_beta", "learning_rate")
SMOKE_STEPS = 10
CKPT_EVERY = 50


def _toml(p: Path) -> dict:
    try:
        import tomllib
    except ModuleNotFoundError:
        import tomli as tomllib
    with open(p, "rb") as f:
        return tomllib.load(f)


def arm_cfg(arm: str, path: Path = ARMS) -> dict:
    d = _toml(Path(path))
    a = (d.get("arm") or {}).get(arm)
    if a is None:
        raise ValueError(f"arm {arm} not in {Path(path).name}")
    dflt = {k: v for k, v in ((d.get("defaults") or {}).get("rw") or {}).items() if k not in HYPER_KEYS}
    return {**dflt, **a}


def scheduled(arm: str, date: str, path: Path = SCHEDULE) -> bool:
    d = _toml(Path(path))
    for n in d.get("night", []):
        if n.get("date") == date and any(arm in (j.get("arms") or []) for j in n.get("job", [])):
            return True
    return False


def in_blocked_window(t: dt.time) -> bool:
    return WINDOW_BLOCKED[0] <= t < WINDOW_BLOCKED[1]


def gate_run(arm: str, smoke: bool, now: dt.datetime, schedule: Path = SCHEDULE) -> str | None:
    if smoke:
        return "refused: smoke run inside 19:00-23:30" if in_blocked_window(now.time()) else None
    if not scheduled(arm, now.strftime("%Y-%m-%d"), schedule):
        return f"SKIPPED: {arm} not scheduled for {now.strftime('%Y-%m-%d')}"
    return None


def read_rows(p: Path) -> list[dict]:
    out = []
    for ln in Path(p).read_text(encoding="utf-8").splitlines():
        if ln.strip():
            r = json.loads(ln)
            if isinstance(r.get("src"), str) and r["src"].strip():
                out.append(r)
    return out


def dataset_sha(rows: list[dict]) -> str:
    h = hashlib.sha256()
    for r in rows:
        h.update(json.dumps({k: r.get(k) for k in ("src", "prev", "fix")}, sort_keys=True).encode())
    return h.hexdigest()


def adapter_rank(adapter_dir: Path) -> int:
    return int(json.loads((Path(adapter_dir) / "adapter_config.json").read_text())["r"])


def gguf_cmd(adapter: Path, out: Path, base_dir: str, script: str = "convert_lora_to_gguf.py") -> list[str]:
    return [sys.executable, script, str(adapter), "--base", base_dir, "--outfile", str(out)]


def export_and_loadtest(adapter: Path, out_dir: Path, base_dir: str | None, run=None, load_test=None) -> dict:
    if run is None or load_test is None or not base_dir:
        return {"gguf": "pending", "load_test": "pending"}
    gg = Path(out_dir) / "adapter.gguf"
    r = run(gguf_cmd(adapter, gg, base_dir))
    if getattr(r, "returncode", 1) != 0 or not gg.exists():
        return {"gguf": "failed", "load_test": "not run"}
    return {"gguf": str(gg), "gguf_bytes": gg.stat().st_size, "load_test": load_test(gg)}


def write_candidate(out_dir: Path, rec: dict, ab: list[dict] | None = None) -> Path:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    if ab:
        with open(out_dir / "ab_pairs.jsonl", "w", encoding="utf-8") as f:
            for x in ab:
                f.write(json.dumps(x, ensure_ascii=False) + "\n")
        rec = {**rec, "ab_pairs": "ab_pairs.jsonl", "ab_n": len(ab)}
    C.atomic_write(out_dir / "candidate.json", rec)
    return out_dir / "candidate.json"


def clean_completion(c) -> str:
    if isinstance(c, list):
        c = c[-1].get("content", "") if c else ""
    return (c or "").split("\n")[0].strip().strip('"')


def hypers(cfg: dict) -> dict:
    miss = [k for k in HYPER_KEYS if cfg.get(k) is None]
    if miss:
        raise ValueError(f"arms.toml [arm.R3] has no {miss}: refused (V6b adds none; the lead sets them with a new EXPECTED.sha256)")
    return {k: cfg[k] for k in HYPER_KEYS}


def make_reward_func(scorer=None):
    def rf(prompts, completions, src=None, fix=None, **kw):
        n = len(completions)
        src = src or [""] * n
        fix = fix or [None] * n
        return [reward_fn(s, clean_completion(c), f, scorer) for s, c, f in zip(src, completions, fix)]
    return rf


def trl_engine(rows: list[dict], out_dir: Path, hp: dict, sft_adapter: Path, steps: int, rank: int, auditor: Auditor,
               deadline_ts: float | None, tc: dict) -> dict:
    C.add_paths()
    import unsloth  # noqa: F401  (before trl)
    from unsloth import FastLanguageModel
    from datasets import Dataset
    from transformers import TrainerCallback
    from trl import GRPOConfig, GRPOTrainer
    from eval import baseline as B

    g = B.grader()
    model, tok = FastLanguageModel.from_pretrained(str(sft_adapter), max_seq_length=tc["max_len"], load_in_4bit=True, dtype=None)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    ds = Dataset.from_list([{"prompt": [{"role": "system", "content": g["prompt"]},
                                        {"role": "user", "content": B.rw_user_message({"src": r["src"], "prev": r.get("prev") or ""})}],
                             "src": r["src"], "fix": r.get("fix") or ""} for r in rows])
    want = dict(output_dir=str(Path(out_dir) / "trainer"), max_steps=steps, learning_rate=hp["learning_rate"],
                num_generations=int(hp["group_size"]), beta=hp["kl_beta"], per_device_train_batch_size=int(hp["group_size"]),
                gradient_accumulation_steps=tc["grad_accum"], max_completion_length=int(tc["max_len"] // 4), bf16=True,
                logging_steps=1, save_strategy="steps", save_steps=CKPT_EVERY, save_total_limit=2, report_to="none", seed=int(hp.get("seed", 7)),
                lr_scheduler_type="cosine", warmup_ratio=0.05)
    ok = set(inspect.signature(GRPOConfig).parameters)
    crit = ("max_steps", "learning_rate", "num_generations", "beta")
    if any(k not in ok for k in crit):
        raise RuntimeError(f"installed TRL's GRPOConfig lacks {[k for k in crit if k not in ok]}: refused")
    args = GRPOConfig(**{k: v for k, v in want.items() if k in ok})

    t_steps: list[float] = []

    class Mon(TrainerCallback):
        t = None

        def on_step_begin(self, a, state, control, **kw):
            Mon.t = time.time()

        def on_step_end(self, a, state, control, **kw):
            t_steps.append(time.time() - Mon.t)

            def gen(items):
                outs = []
                for it in items:
                    msgs = [{"role": "system", "content": g["prompt"]},
                            {"role": "user", "content": B.rw_user_message({"src": it["src"], "prev": it.get("prev") or ""})}]
                    ids = tok.apply_chat_template(msgs, add_generation_prompt=True, return_tensors="pt").to(model.device)
                    o = model.generate(ids, max_new_tokens=int(len(it["src"].split()) * 2.4) + 12, do_sample=False)
                    outs.append(clean_completion(tok.decode(o[0][ids.shape[1]:], skip_special_tokens=True)))
                return outs
            auditor.at_step(state.global_step, gen)
            if auditor.stopped or (deadline_ts and time.time() > deadline_ts):
                control.should_training_stop = True
            return control

    tr = GRPOTrainer(model=model, reward_funcs=[make_reward_func()], args=args, train_dataset=ds, processing_class=tok,
                     callbacks=[Mon()])
    tr.train()
    adir = Path(out_dir) / "adapter"
    model.save_pretrained(str(adir))
    tok.save_pretrained(str(adir))
    rw = [h["reward"] for h in tr.state.log_history if "reward" in h]
    import torch
    return {"steps_done": tr.state.global_step, "adapter": str(adir), "reward_first": rw[0] if rw else None,
            "reward_last": rw[-1] if rw else None, "reward_mean": sum(rw) / len(rw) if rw else None,
            "step_s_mean": sum(t_steps) / len(t_steps) if t_steps else None, "peak_vram_mb": round(torch.cuda.max_memory_allocated() / 2 ** 20),
            "stopped_by_audit": auditor.stopped}


def run(rows: list[dict], out_dir: Path, sft_adapter: Path, cfg: dict, smoke: bool = False, seed: int = 7, engine=trl_engine,
        tc: dict | None = None, deadline_ts: float | None = None, clock=time.time, exporter=export_and_loadtest, scorer=None) -> dict:
    out_dir = Path(out_dir)
    rank_cfg = check_rank(cfg.get("lora_rank", 16), "R3")
    rank_ad = check_rank(adapter_rank(sft_adapter), "R3")
    hp = {**hypers(cfg), "seed": seed}
    if not rows:
        rec = {"arm": "R3", "status": "SKIPPED: data", "rows": 0}
        write_candidate(out_dir, rec)
        return rec
    steps = SMOKE_STEPS if smoke else int(cfg.get("max_steps") or (tc or {}).get("max_steps") or 0)
    if steps <= 0:
        raise ValueError("no max_steps for R3 (arms.toml or coach [train]): refused")
    aud = Auditor([{"src": r["src"], "fix": r.get("fix"), "prev": r.get("prev")} for r in rows], out_dir / "audit.jsonl",
                  every=1 if smoke else AUDIT_EVERY, scorer=scorer)
    t0 = clock()
    r = engine(rows, out_dir, hp, Path(sft_adapter), steps, rank_ad, aud, deadline_ts, tc or {})
    minutes = round((clock() - t0) / 60, 2)
    hack = [h["hack_rate"] for h in aud.history]
    rec = {"arm": "R3", "status": "ABORTED: reward hack audit" if r.get("stopped_by_audit") else "ok", "smoke": smoke, "seed": seed,
           "rank": rank_ad, "rank_cfg": rank_cfg, "rows": len(rows), "fix_rows": sum(1 for x in rows if needs_change(x["src"], x.get("fix"))),
           "dataset_sha256": dataset_sha(rows), "hypers_from": "queue/arms.toml [arm.R3]", "steps_planned": steps,
           "gpu_minutes": minutes, "audit_every": aud.every, "audit_hack_rates": hack, "promotable": False,
           **{k: r.get(k) for k in ("steps_done", "adapter", "reward_first", "reward_last", "reward_mean", "step_s_mean", "peak_vram_mb")}}
    if r.get("adapter"):
        rec.update(exporter(Path(r["adapter"]), out_dir, (tc or {}).get("base_model")))
    write_candidate(out_dir, rec, r.get("ab"))
    return rec


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="PC only: R3 GRPO probe")
    ap.add_argument("--rows", required=True)
    ap.add_argument("--sft-adapter", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--smoke", action="store_true", help="10 steps")
    ap.add_argument("--deadline", help="HH:MM")
    a = ap.parse_args(argv)
    why = gate_run("R3", a.smoke, C.now())
    if why:
        print(why)
        return 0 if why.startswith("SKIPPED") else 2
    from .train_cycle import load_train_cfg
    tc = load_train_cfg()
    dl = C.parse_deadline(a.deadline)
    rec = run(read_rows(Path(a.rows)), Path(a.out), Path(a.sft_adapter), arm_cfg("R3"), a.smoke, tc=tc,
              deadline_ts=dl.timestamp() if dl else None,
              exporter=lambda ad, od, base: export_and_loadtest(ad, od, base, run=lambda c: subprocess.run(c, capture_output=True), load_test=None))
    print(json.dumps({k: rec.get(k) for k in ("arm", "status", "steps_done", "gpu_minutes", "step_s_mean", "reward_mean", "gguf")}))
    return 0 if rec["status"] in ("ok", "SKIPPED: data") else 3


if __name__ == "__main__":
    sys.exit(main())
