#!/usr/bin/env python3
import argparse
import datetime as dt
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "queue"))
import run as qrun  # noqa: E402


def stage_left_s(p: dict) -> float:
    if "est_s" in p:
        return float(p["est_s"])
    left = max(0.0, float(p.get("steps_total", 0)) - float(p.get("steps_done", 0)))
    return left * float(p.get("sec_per_step", 0)) + float(p.get("eval_s", 0))


def read_progress(run_dir: Path) -> dict:
    out = {}
    for f in sorted((Path(run_dir) / "progress").glob("*.json")):
        try:
            out[f.stem] = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
    return out


def _at(now: dt.datetime, s: str, after: dt.datetime | None = None) -> dt.datetime:
    t = qrun.hm(now, s)
    base = after or now
    if t < base - dt.timedelta(hours=12):
        t += dt.timedelta(days=1)
    return t


def hard_stop_deadline(cfg: dict, now: dt.datetime) -> dt.datetime:
    hs = _at(now, cfg["window"]["overrun_hard_stop"])
    return hs if hs > now else hs + dt.timedelta(days=1)


def decide(cfg: dict, state: dict, now: dt.datetime, progress: dict) -> dict:
    done = set((state or {}).get("done", {}))
    pending = {k: v for k, v in progress.items() if k not in done}
    left_s = sum(stage_left_s(v) for v in pending.values())
    eta = now + dt.timedelta(seconds=left_s)
    end = _at(now, cfg["window"]["end"])
    if eta <= end:
        return {"action": "none", "eta": eta.isoformat(timespec="minutes"), "left_min": round(left_s / 60, 1)}
    stage = max(pending, key=lambda k: stage_left_s(pending[k])) if pending else "?"
    if not cfg["window"].get("overrun_allowed"):
        return {"action": "stop_at_end", "eta": eta.isoformat(timespec="minutes"), "left_min": round(left_s / 60, 1),
                "stage": stage, "deadline": end.isoformat(timespec="minutes"),
                "msg": f"voice-improve: {stage} needs about {round((eta - end).total_seconds() / 60)} min more, but overrun is off. "
                       f"It stops at {end:%H:%M} with a checkpoint and resumes next night."}
    hs = hard_stop_deadline(cfg, now)
    return {"action": "overrun", "eta": eta.isoformat(timespec="minutes"), "left_min": round(left_s / 60, 1),
            "stage": stage, "deadline": hs.isoformat(timespec="minutes"), "msg": overrun_msg(stage, now, eta)}


def overrun_msg(stage: str, now: dt.datetime, eta: dt.datetime) -> str:
    n = max(1, round((eta - now).total_seconds() / 60))
    return (f"voice-improve: {stage} needs about {n} min more (done about {eta:%H:%M}). Leave the PC on. "
            f"It shuts down by itself when done. Cancel: ssh pc \"shutdown /a\"")


def hard_stop_msg(stage: str, now: dt.datetime) -> str:
    return (f"voice-improve: hard stop at {now:%H:%M}. {stage} saved a checkpoint and stopped; it resumes next night. "
            f"Shutdown checks run next.")


def mark_overrun(state: dict, now: dt.datetime, eta: str) -> dict:
    state["overrun"] = {"entered": True, "at": now.isoformat(timespec="seconds"), "eta": eta}
    return state


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", required=True)
    ap.add_argument("--now", help="HH:MM (tests and dry runs)")
    ap.add_argument("--config")
    a = ap.parse_args(argv)
    cfg = qrun.load_config(a.config)
    sp = Path(a.state)
    state = json.loads(sp.read_text()) if sp.exists() else {}
    now = dt.datetime.now(qrun.tz(cfg))
    if a.now:
        now = qrun.hm(now, a.now)
    print(json.dumps(decide(cfg, state, now, read_progress(sp.parent)), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
