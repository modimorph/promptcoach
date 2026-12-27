from __future__ import annotations

import json
import math
import os
import subprocess
import time
from pathlib import Path

from . import common as C
from .rank_guard import check_rank

MIN_FREE_MB = 6000
CKPT_EVERY = 50
RANK = 16


def free_vram_mb() -> int:
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True, timeout=30).stdout
    return sum(int(x) for x in out.split())


def load_train_cfg() -> dict:
    C.add_paths()
    from coachlab import config as CC
    cfg = CC.load(os.environ.get("COACH_CONFIG") or str(C.COACH_CFG))
    if not os.environ.get("COACH_OVERLAY") and C.COACH_PC_CFG.exists():
        try:
            import tomllib
        except ModuleNotFoundError:
            import tomli as tomllib
        with open(C.COACH_PC_CFG, "rb") as f:
            CC.merge(cfg, tomllib.load(f))
    return cfg["train"]


def plan_steps(n_rows: int, tc: dict, max_steps: int | None) -> int:
    eff = tc["batch_size"] * tc["grad_accum"]
    return min(max_steps or tc["max_steps"], max(1, math.ceil(2 * n_rows / eff)))


def newest_checkpoint(trainer_dir: Path) -> Path | None:
    cks = [p for p in Path(trainer_dir).glob("checkpoint-*") if p.name.split("-")[-1].isdigit()]
    return max(cks, key=lambda p: int(p.name.split("-")[-1])) if cks else None


def unsloth_engine(rows: list[dict], out_dir: Path, tc: dict, steps: int, rank: int, deadline_ts: float | None) -> dict:
    C.add_paths()
    import unsloth  # noqa: F401  (before trl)
    from unsloth import FastLanguageModel
    from datasets import Dataset
    from transformers import TrainerCallback
    from coachlab import train as CT

    model, tok = FastLanguageModel.from_pretrained(tc["base_model"], max_seq_length=tc["max_len"], load_in_4bit=True, dtype=None)
    model = FastLanguageModel.get_peft_model(model, r=rank, lora_alpha=tc["lora_alpha"], lora_dropout=0.0,
                                             target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
                                             use_gradient_checkpointing="unsloth")
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    data = CT.shuffled(CT.render_rows(tok, "sft", rows), 7)

    class Deadline(TrainerCallback):
        def on_step_end(self, args, state, control, **kw):
            if deadline_ts and time.time() > deadline_ts:
                control.should_training_stop = True
                control.should_save = True
            return control

    Trainer, Cfg = CT.trainer_classes("sft")
    tdir = Path(out_dir) / "trainer"
    args = Cfg(**CT.pick_strict(Cfg, CT.CRITICAL["sft"], output_dir=str(tdir), max_steps=steps, per_device_train_batch_size=tc["batch_size"],
                                gradient_accumulation_steps=tc["grad_accum"], learning_rate=CT.arm_lr(tc, "sft"), logging_steps=5,
                                logging_first_step=True, save_strategy="steps", save_steps=CKPT_EVERY, save_total_limit=2, bf16=True,
                                report_to="none", max_length=tc["max_len"], seed=7, lr_scheduler_type="cosine", warmup_ratio=0.05))
    kw = {"model": model, "args": args, "train_dataset": Dataset.from_list(data), "callbacks": [Deadline()]}
    try:
        tr = Trainer(processing_class=tok, **kw)
    except TypeError:
        tr = Trainer(tokenizer=tok, **kw)
    ck = newest_checkpoint(tdir)
    res = tr.train(resume_from_checkpoint=str(ck) if ck else None)
    stopped = bool(deadline_ts and time.time() > deadline_ts and tr.state.global_step < steps)
    adir = Path(out_dir) / "adapter"
    if not stopped:
        model.save_pretrained(str(adir))
        tok.save_pretrained(str(adir))
    import torch
    peak = round(torch.cuda.max_memory_allocated() / 2 ** 20)
    return {"steps_done": tr.state.global_step, "train_loss": getattr(res, "training_loss", None), "adapter": None if stopped else str(adir),
            "peak_vram_mb": peak, "stopped_by_deadline": stopped, "resumed_from": ck.name if ck else None}


def train(rows: list[dict], out_dir: Path, tc: dict, deadline_ts: float | None, max_steps: int | None = None, rank: int = RANK,
          free_mb=free_vram_mb, engine=unsloth_engine, clock=time.time) -> dict:
    check_rank(rank, "sft")
    check_rank(tc.get("lora_r", rank), "sft")
    base = {"arm": "sft", "rank": rank, "qlora": True, "rows": len(rows)}
    min_rows = tc.get("min_rows", {}).get("sft", 1)
    if max_steps is None and len(rows) < min_rows:
        return {**base, "status": f"SKIPPED: rows {len(rows)} < {min_rows}"}
    if deadline_ts and clock() >= deadline_ts:
        return {**base, "status": "SKIPPED: deadline"}
    try:
        free = free_mb()
    except Exception as e:
        return {**base, "status": "SKIPPED: vram", "why": f"nvidia-smi failed: {type(e).__name__}"}
    if free < MIN_FREE_MB:
        return {**base, "status": "SKIPPED: vram", "free_mb": free, "need_mb": MIN_FREE_MB}
    steps = plan_steps(len(rows), tc, max_steps)
    t0 = clock()
    r = engine(rows, Path(out_dir), tc, steps, rank, deadline_ts)
    minutes = round((clock() - t0) / 60, 2)
    out = {**base, "steps_planned": steps, "minutes": minutes, "free_mb_before": free, **{k: r.get(k) for k in
           ("steps_done", "train_loss", "adapter", "peak_vram_mb", "resumed_from")}}
    out["status"] = "SKIPPED: deadline" if r.get("stopped_by_deadline") else "ok"
    return out
