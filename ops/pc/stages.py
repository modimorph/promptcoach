#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import traceback
from pathlib import Path

LAB = Path(os.environ.get("COACH_LAB", "/mnt/c/cluster/prompt-coach/lab"))
sys.path.insert(0, str(LAB))


CHAIN_STAGES = ["inputs", "regate", "teacher", "datasets", "choose_arm", "train", "eval_gen", "judge", "decide", "report"]


def window_now(now: dt.datetime) -> str:
    m = now.hour * 60 + now.minute
    s, e = (m - 2) % 1440, (m - 3) % 1440
    return f"{s // 60:02d}:{s % 60:02d}-{e // 60:02d}:{e % 60:02d}"


def apply_overrides(cfg: dict, now: dt.datetime, base: str | None, env=os.environ) -> dict:
    cfg["period"]["train_window"] = window_now(now)
    w = env.get("COACH_WRITER_URL")
    if w:
        cfg["teacher"]["base_url"] = w
        for j in cfg.get("judges", []):
            if j.get("name") == "writer":
                j["url"] = w
    h = env.get("COACH_PC_HOST")
    if h:
        cfg["guard"]["comfy_urls"] = [f"http://{h}:8188", f"http://{h}:8189"]
    if base:
        cfg["train"]["base_model"] = os.path.expanduser(base)
    return cfg


def classify(state: dict, names: list[str]) -> int:
    done = state.get("done", {})
    if all(n in done for n in names):
        return 0
    if any(v.get("stop_period") for v in done.values()):
        return 6
    return 4


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--period", required=True)
    ap.add_argument("--stages", required=True)
    ap.add_argument("--base")
    a = ap.parse_args(argv)
    if os.environ.get("COACH_NO_UNSLOTH") == "1":
        sys.modules["unsloth"] = None
    from coachlab import config as C
    from coachlab import guard as G
    from coachlab import nightly as N
    from coachlab import pc_stages as S

    names = [x for x in a.stages.split(",") if x]
    lab_names = [s.name for s in S.STAGES]
    if lab_names != CHAIN_STAGES:
        print(f"STAGE_ERROR lab stage list changed: {lab_names}; update CHAIN_STAGES and ops/pc_up_chain.sh")
        return 5
    unknown = set(names) - {s.name for s in S.STAGES}
    if unknown:
        print(f"unknown stages {sorted(unknown)}")
        return 5
    cfg = apply_overrides(C.load(), dt.datetime.now(G.tz()), a.base)
    sp = C.P(cfg["paths"]["state_dir"]) / "runs" / a.period / "state.json"
    if sp.exists():
        st = json.loads(sp.read_text())
        stops = {k: v.get("why") for k, v in st.get("done", {}).items() if v.get("stop_period")}
        if stops:
            print("EARLY_STOP " + json.dumps(stops))
            return 6
    stages = [s for s in S.STAGES if s.name in names]
    try:
        st = N.run(cfg, stages, period=a.period)
    except N.Locked as e:
        print(f"LOCKED {e}")
        return 3
    except Exception as e:  # noqa: BLE001
        print(f"STAGE_ERROR {type(e).__name__}: {e}")
        traceback.print_exc(limit=4)
        return 5
    rc = classify(st, names)
    out = {n: st.get("done", {}).get(n) for n in names}
    print("RESULT " + json.dumps({"rc": rc, "stopped": st.get("stopped"), "done": out}, default=str)[:4000])
    return rc


if __name__ == "__main__":
    sys.exit(main())
