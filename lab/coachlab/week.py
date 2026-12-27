from __future__ import annotations

import datetime as dt
import json
import os
import tomllib
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
TRAIN_KEYS = {"lr", "max_steps", "lora_r", "lora_alpha"}


def path() -> Path:
    return Path(os.environ.get("COACH_WEEK_SCHEDULE", str(LAB / "week_schedule.toml")))


def load(p: Path | str | None = None) -> dict | None:
    p = Path(p) if p else path()
    if not p.exists():
        return None
    with open(p, "rb") as f:
        return tomllib.load(f)


def period_date(period: str) -> dt.date | None:
    try:
        return dt.datetime.strptime(period.split("-")[1][:8], "%Y%m%d").date()
    except (IndexError, ValueError):
        return None


def in_week(sched: dict, day: dt.date) -> bool:
    w = sched.get("week", {})
    return dt.date.fromisoformat(w["start"]) <= day <= dt.date.fromisoformat(w["end"])


def night(sched: dict | None, day: dt.date | None) -> dict | None:
    if not sched or not day or not in_week(sched, day):
        return None
    return next((n for n in sched.get("night", []) if n["date"] == day.isoformat()), None)


def day_entry(sched: dict | None, day: dt.date) -> dict | None:
    if not sched or not in_week(sched, day):
        return None
    return next((d for d in sched.get("day", []) if d["date"] == day.isoformat()), None)


def _read(p: Path) -> list[dict]:
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()]


def class_counts(ds_dir: Path) -> dict:
    kto = _read(ds_dir / "kto.jsonl")
    dpo = _read(ds_dir / "dpo.jsonl")
    post_edit = 0
    for r in dpo:
        orig = next((m["content"] for m in reversed(r["prompt"]) if m["role"] == "user"), None)
        if r["chosen"][0]["content"] != orig:
            post_edit += 1
    return {"kto_true": sum(1 for r in kto if r.get("label") is True),
            "kto_false": sum(1 for r in kto if r.get("label") is False), "dpo_post_edit": post_edit}


def arm_ok(arm: str, counts: dict, cls: dict, mins: dict) -> tuple[bool, str]:
    if arm == "sft":
        n = counts.get("sft", 0)
        return (n >= mins["sft"], f"sft rows {n} < {mins['sft']}")
    if arm in ("kto", "dpo"):
        ho = counts.get("heldout", 0)
        if ho < mins["rl_heldout"]:
            return False, f"{arm}: held-out labelled events {ho} < {mins['rl_heldout']} (approval gate cannot pass)"
    if arm == "kto":
        n, t, f = counts.get("kto", 0), cls.get("kto_true", 0), cls.get("kto_false", 0)
        if n < mins["kto"]:
            return False, f"kto rows {n} < {mins['kto']}"
        if min(t, f) < mins["kto_each_class"]:
            return False, f"kto classes true={t} false={f}, need {mins['kto_each_class']} each"
        return True, ""
    if arm == "dpo":
        n, pe = counts.get("dpo", 0), cls.get("dpo_post_edit", 0)
        if n < mins["dpo"]:
            return False, f"dpo pairs {n} < {mins['dpo']}"
        if pe < mins["dpo_post_edit"]:
            return False, f"dpo post-edit pairs {pe} < {mins['dpo_post_edit']}"
        return True, ""
    return False, f"arm {arm} is not schedulable (GRPO needs its entry test, see ARMS.md)"


def pick(n: dict, counts: dict, cls: dict, mins: dict) -> dict:
    skipped = []
    for i, arm in enumerate([n["arm"], *n.get("fallback", [])]):
        ok, why = arm_ok(arm, counts, cls, mins)
        if not ok:
            skipped.append(why)
            continue
        main = i == 0
        tr = dict(n.get("train" if main else "fallback_train", {}) or {})
        bad = set(tr) - TRAIN_KEYS
        if bad:
            raise ValueError(f"week_schedule {n.get('id')}: train overrides not allowed: {sorted(bad)}")
        return {"arm": arm, "scheduled": n["arm"], "fallback_used": not main, "train": tr,
                "init": n.get("init", "champion") if main or arm != "sft" else "base", "skipped": skipped,
                "night_id": n.get("id"), "hypothesis": n.get("hypothesis" if main else "fallback_hypothesis", n.get("hypothesis", ""))}
    return {"arm": None, "scheduled": n["arm"], "fallback_used": False, "train": {}, "init": None, "skipped": skipped,
            "night_id": n.get("id"), "hypothesis": n.get("hypothesis", "")}


def apply_train(cfg_train: dict, arm: str, overrides: dict) -> dict:
    t = json.loads(json.dumps(cfg_train))
    for k, v in (overrides or {}).items():
        t[k] = v
        if k == "lr":
            t.setdefault("lr_by_arm", {})[arm] = v
    return t
