from __future__ import annotations

import argparse
import dataclasses
import hashlib
import json
import math
import sys
import time
from pathlib import Path

from . import config as C
from .harvest import read_jsonl


def render_prompt(tok, msgs: list[dict]) -> str:
    try:
        return tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    except TypeError:
        return tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)


def render_rows(tok, arm: str, rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        p = render_prompt(tok, r["prompt"])
        if arm == "sft":
            out.append({"prompt": p, "completion": r["completion"][0]["content"]})
        elif arm == "kto":
            out.append({"prompt": p, "completion": r["completion"][0]["content"], "label": bool(r["label"])})
        elif arm == "dpo":
            out.append({"prompt": p, "chosen": r["chosen"][0]["content"], "rejected": r["rejected"][0]["content"]})
    return out


def kto_weights(rows: list[dict]) -> tuple[float, float]:
    nd = sum(r["label"] for r in rows)
    nu = len(rows) - nd
    if not nd or not nu:
        return 1.0, 1.0
    ratio = nd / nu
    if ratio < 1:
        return round(1.0 / ratio, 3), 1.0
    if ratio > 4 / 3:
        return 1.0, round(ratio / (4 / 3), 3)
    return 1.0, 1.0


def pick(cls, **kw):
    names = {f.name for f in dataclasses.fields(cls)}
    aliases = {"max_length": ["max_seq_length"], "warmup_ratio": ["warmup_steps"]}
    out = {}
    for k, v in kw.items():
        if k in names:
            out[k] = v
        else:
            for a in aliases.get(k, []):
                if a in names:
                    out[a] = v
    return out


CRITICAL = {"sft": ["max_length", "learning_rate", "max_steps"],
            "kto": ["max_length", "learning_rate", "max_steps", "beta", "desirable_weight", "undesirable_weight"],
            "dpo": ["max_length", "learning_rate", "max_steps", "beta"]}


def pick_strict(cls, required: list[str], **kw) -> dict:
    out = pick(cls, **kw)
    names = {f.name for f in dataclasses.fields(cls)}
    aliases = {"max_length": ["max_seq_length"]}
    lost = [k for k in required if k in kw and k not in names and not any(a in names for a in aliases.get(k, []))]
    if lost:
        raise ValueError(f"{cls.__name__} of the installed TRL does not take {lost}: update coachlab/train.py before training")
    return out


def arm_lr(tc: dict, arm: str) -> float:
    return float(tc.get("lr_by_arm", {}).get(arm, tc["lr"]))


def shuffled(rows: list[dict], seed: int = 7) -> list[dict]:
    import random
    out = list(rows)
    random.Random(seed).shuffle(out)
    return out


def ref_check(logs: dict, tol: float = 0.05) -> str | None:
    r = [abs(float(logs[k])) for k in ("rewards/chosen", "rewards/rejected") if k in logs and logs[k] is not None]
    if not r:
        return None
    if max(r) > tol:
        return f"reference model is not the starting policy: first-step rewards {logs.get('rewards/chosen')}, {logs.get('rewards/rejected')} > {tol}"
    return None


def check_loading(info: dict):
    miss = [k for k in (info or {}).get("missing_keys", []) if not k.endswith("lm_head.weight")]
    if miss:
        raise RuntimeError(f"{len(miss)} missing weights after load (first: {miss[:3]}): wrong model class or key mapping")


def model_class_name(base_cfg: dict) -> str:
    arch = (base_cfg.get("architectures") or [None])[0]
    return arch or "AutoModelForCausalLM"


def load_base_model(base: str):
    import torch
    import transformers
    name = model_class_name(json.loads((Path(base) / "config.json").read_text()))
    cls = getattr(transformers, name, None)
    if cls is None:
        cls = transformers.AutoModelForImageTextToText if "ConditionalGeneration" in name else transformers.AutoModelForCausalLM
    model, info = cls.from_pretrained(base, dtype=torch.bfloat16, device_map="cuda", output_loading_info=True)
    check_loading(info)
    return model


def _load_hf(base: str):
    return load_base_model(base)


def load_model(base: str, max_len: int, tc: dict, init_adapter: str | None = None):
    if init_adapter:
        import torch
        from peft import PeftModel
        from transformers import AutoModelForCausalLM, AutoTokenizer
        tok = AutoTokenizer.from_pretrained(base)
        model = _load_hf(base)
        import warnings
        with warnings.catch_warnings():
            warnings.filterwarnings("error", message=".*(missing|unexpected) adapter keys.*")
            pm = PeftModel.from_pretrained(model, init_adapter, is_trainable=True, adapter_name="train")
            pm.load_adapter(init_adapter, adapter_name="reference")
        pm.set_adapter("train")
        return pm, tok, "peft-from-champion"
    try:
        import unsloth  # noqa: F401  (must import before trl)
        from unsloth import FastLanguageModel
        model, tok = FastLanguageModel.from_pretrained(base, max_seq_length=max_len, load_in_4bit=False, dtype=None)
        model = FastLanguageModel.get_peft_model(model, r=tc["lora_r"], lora_alpha=tc["lora_alpha"], lora_dropout=0.0,
                                                 target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
                                                 use_gradient_checkpointing="unsloth")
        return model, tok, "unsloth"
    except ImportError:
        import torch
        from peft import LoraConfig, get_peft_model
        from transformers import AutoModelForCausalLM, AutoTokenizer
        tok = AutoTokenizer.from_pretrained(base)
        model = _load_hf(base)
        model = get_peft_model(model, LoraConfig(r=tc["lora_r"], lora_alpha=tc["lora_alpha"], lora_dropout=0.0, task_type="CAUSAL_LM",
                                                 target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]))
        return model, tok, "transformers+peft"


def trainer_classes(arm: str):
    import trl
    if arm == "sft":
        return trl.SFTTrainer, trl.SFTConfig
    if arm == "dpo":
        return trl.DPOTrainer, trl.DPOConfig
    try:
        return trl.KTOTrainer, trl.KTOConfig
    except AttributeError:
        from trl.experimental.kto import KTOConfig, KTOTrainer
        return KTOTrainer, KTOConfig


def train(arm: str, data_dir: Path, out_dir: Path, cfg: dict, deadline: float, max_steps: int | None = None,
          addresses: list[str] | None = None, period: str = "", init_adapter: str | None = None) -> dict:
    from datasets import Dataset
    from transformers import TrainerCallback

    tc = cfg["train"]
    rows = read_jsonl(Path(data_dir) / f"{arm}.jsonl")
    if len(rows) < tc["min_rows"][arm]:
        raise ValueError(f"{arm}: {len(rows)} rows < min {tc['min_rows'][arm]}")
    model, tok, backend = load_model(tc["base_model"], tc["max_len"], tc, init_adapter)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    if arm in ("kto", "dpo"):
        tok.padding_side = "left"
    data = shuffled(render_rows(tok, arm, rows), 7)
    eff = tc["batch_size"] * tc["grad_accum"]
    steps = min(max_steps or tc["max_steps"], max(1, math.ceil(2 * len(data) / eff)))

    class Deadline(TrainerCallback):
        def on_step_end(self, args, state, control, **kw):
            if time.time() > deadline:
                control.should_training_stop = True
            return control

    ref_err = []

    class RefCheck(TrainerCallback):
        def on_log(self, args, state, control, logs=None, **kw):
            if ref_err or arm not in ("kto", "dpo") or not logs:
                return control
            why = ref_check(logs)
            if why or any(k in logs for k in ("rewards/chosen", "rewards/rejected")):
                ref_err.append(why or "ok")
            if why:
                control.should_training_stop = True
            return control

    Trainer, Cfg = trainer_classes(arm)
    extra = {}
    if arm == "kto":
        dw, uw = kto_weights(data)
        extra = {"desirable_weight": dw, "undesirable_weight": uw, "beta": 0.1}
    if arm == "dpo":
        extra = {"beta": 0.1}
    if init_adapter:
        extra.update(model_adapter_name="train", ref_adapter_name="reference")
    args = Cfg(**pick_strict(Cfg, CRITICAL[arm], output_dir=str(out_dir / "trainer"), max_steps=steps, per_device_train_batch_size=tc["batch_size"],
                             gradient_accumulation_steps=tc["grad_accum"], learning_rate=arm_lr(tc, arm), logging_steps=5,
                             logging_first_step=True, save_strategy="no", bf16=True, report_to="none", max_length=tc["max_len"], seed=7,
                             lr_scheduler_type="cosine", warmup_ratio=0.05, **extra))
    kw = {"model": model, "args": args, "train_dataset": Dataset.from_list(data), "callbacks": [Deadline(), RefCheck()]}
    try:
        tr = Trainer(processing_class=tok, **kw)
    except TypeError:
        tr = Trainer(tokenizer=tok, **kw)
    t0 = time.time()
    res = tr.train()
    if ref_err and ref_err[0] != "ok":
        raise RuntimeError(ref_err[0] + " (training stopped; nothing saved)")
    adir = out_dir / "adapter"
    if init_adapter:
        model.save_pretrained(str(out_dir / "adapter_multi"), selected_adapters=["train"])
        adir = out_dir / "adapter_multi" / "train"
    else:
        model.save_pretrained(str(adir))
    tok.save_pretrained(str(adir))
    h = hashlib.sha1(b"".join(p.read_bytes()[:1 << 20] for p in sorted(adir.glob("*.safetensors")))).hexdigest()[:6]
    meta = {"id": f"lora-{period}-{arm}-{h}", "arm": arm, "adapter": str(adir), "base_model": tc["base_model"], "backend": backend,
            "init_adapter": init_adapter, "rows": len(data), "steps_planned": steps, "steps_done": tr.state.global_step, "train_loss": getattr(res, "training_loss", None),
            "sec": round(time.time() - t0, 1), "ref_check": (ref_err or ["not logged"])[0],
            "lr": arm_lr(tc, arm), "stopped_by_deadline": time.time() > deadline, "addresses": addresses or [],
            "log_tail": tr.state.log_history[-5:]}
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=1, default=str))
    del tr, model
    try:
        import torch
        torch.cuda.empty_cache()
    except Exception:
        pass
    return meta


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=["sft", "kto", "dpo"])
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--deadline-epoch", type=float, default=time.time() + 3600)
    ap.add_argument("--max-steps", type=int)
    ap.add_argument("--config")
    a = ap.parse_args(argv)
    meta = train(a.arm, Path(a.data), Path(a.out), C.load(a.config), a.deadline_epoch, a.max_steps)
    print(json.dumps({k: meta[k] for k in ("id", "rows", "steps_done", "train_loss", "sec")}, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
