from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import sys
import time
from pathlib import Path

RW = Path(__file__).resolve().parent
ROOT = RW.parent
EVAL = ROOT / "eval"
COACH_LAB = Path(os.environ.get("VI_COACH_LAB", str(Path.home() / "cluster/prompt-coach/lab")))
COACH_CFG = COACH_LAB / "config.toml"
COACH_PC_CFG = COACH_LAB / "config.pc.toml"


def add_paths() -> None:
    for p in (str(ROOT), str(COACH_LAB)):
        if p not in sys.path:
            sys.path.insert(0, p)
    cap = str(ROOT / "capture")
    if cap not in sys.path:
        sys.path.append(cap)


def now() -> dt.datetime:
    return dt.datetime.now().astimezone()


def parse_deadline(hhmm: str | None, ref: dt.datetime | None = None) -> dt.datetime | None:
    if not hhmm:
        return None
    ref = ref or now()
    h, m = hhmm.split(":")
    return ref.replace(hour=int(h), minute=int(m), second=0, microsecond=0)


def text_hash(s: str) -> str:
    return hashlib.sha256(" ".join(str(s or "").split()).encode()).hexdigest()[:16]


def atomic_write(p: Path, obj) -> None:
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, sort_keys=True, default=str) + "\n", encoding="utf-8")
    os.replace(tmp, p)


def night_date(night_start: dt.datetime | None = None) -> str:
    return (night_start or now()).strftime("%Y%m%d")


class Steps:

    def __init__(self, state_dir: Path, date: str):
        self.dir = Path(state_dir) / "rw" / date
        self.date = date

    def path(self, step: str) -> Path:
        return self.dir / f"{step}.json"

    def done(self, step: str) -> bool:
        return self.path(step).exists()

    def get(self, step: str) -> dict | None:
        p = self.path(step)
        return json.loads(p.read_text()) if p.exists() else None

    def put(self, step: str, obj: dict) -> None:
        atomic_write(self.path(step), obj)


LIVE_FRESH_S = 300


def live_fresh(max_age_s: float = LIVE_FRESH_S, flag: str | None = None, clock=time.time) -> bool:
    f = flag if flag is not None else os.environ.get("VI_LIVE_FLAG", "")
    if not f:
        return False
    try:
        return clock() - os.path.getmtime(f) < max_age_s
    except OSError:
        return False


def effective_deadline(arg: dt.datetime | None, env: str | None = None) -> dt.datetime | None:
    e = env if env is not None else os.environ.get("VI_DEADLINE", "")
    try:
        ed = dt.datetime.fromisoformat(e) if e else None
    except ValueError:
        ed = None
    cands = [d for d in (arg, ed) if d is not None]
    if not cands:
        return None
    if arg is not None and ed is not None and (arg.tzinfo is None) != (ed.tzinfo is None):
        ed = ed.replace(tzinfo=None) if arg.tzinfo is None else ed.astimezone(arg.tzinfo)
        cands = [arg, ed]
    return min(cands)
