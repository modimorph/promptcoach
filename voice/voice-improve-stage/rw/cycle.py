#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import signal
import sys
import time
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "rw"

from rw import common as C  # noqa: E402
from rw import ab as AB  # noqa: E402

PLAN = ["data", "teacher", "train", "evalgen", "judge", "decision"]
GATE = C.EVAL / "sets" / "rw_gate.json"
RESERVE_TRAIN_MIN = 35
RESERVE_EVAL_MIN = 20
JUDGE_MIN_LEFT_MIN = 15
JUDGE_END_MARGIN_MIN = 2


def _minus(ts: float | None, minutes: float) -> float | None:
    return None if ts is None else ts - 60 * minutes


def _free_gpu() -> None:
    import gc
    gc.collect()
    try:
        import torch
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except Exception:   # noqa: BLE001 (no torch on the Mac)
        pass


GUARD_MARKER = "writer_live_stop"
GUARD_FRESH_S = 120


class GuardedSession:

    def __init__(self, factory, steps_dir: Path, stop_cmd: list[str], flag: str | None = None, popen=None):
        self.factory, self.dir, self.stop_cmd = factory, Path(steps_dir), stop_cmd
        self.flag = flag if flag is not None else os.environ.get("VI_LIVE_FLAG", "")
        self.popen = popen or __import__("subprocess").Popen
        self.w = self.guard = None

    def marker(self) -> Path:
        return self.dir / GUARD_MARKER

    def __call__(self):
        return self

    def __enter__(self):
        self.marker().unlink(missing_ok=True)
        self.w = self.factory()
        self.w.__enter__()
        if getattr(self.w, "started", False) and self.flag:
            self.guard = self.popen([sys.executable, str(Path(__file__).resolve().parent / "writer_guard.py"), "--flag", self.flag,
                                     "--fresh-s", str(GUARD_FRESH_S), "--marker", str(self.marker()), "--parent", str(os.getpid()),
                                     "--", *self.stop_cmd])
        return self

    def __exit__(self, *a):
        try:
            if self.guard is not None and self.guard.poll() is None:
                self.guard.terminate()
                self.guard.wait(10)
        except Exception:  # noqa: BLE001
            pass
        return self.w.__exit__(*a) if self.w is not None else None

    def stop(self) -> bool:
        return C.live_fresh() or self.marker().exists()


def _guarded(steps: C.Steps, factory) -> GuardedSession:
    from coachlab import pc_stages as PS
    return GuardedSession(factory, steps.dir, [PS.POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", r"C:\cluster\stop-writer.ps1"])


def _teacher_step(steps: C.Steps, capture_root: Path, dl_ts: float | None, smoke: bool) -> dict:
    from rw import data as D, teacher_voice as TV
    cands = TV.candidates(D.read_voice_joined(capture_root), D.gate_guard(GATE), set())
    if not cands:
        print("teacher: 0 voice candidates (valid)")
        return {"status": "ok", "candidates": 0, "kept": 0, "asked": 0}
    if C.live_fresh():
        print("teacher: live use in the last 5 min: no writer started (SKIPPED: live)")
        return {"status": "SKIPPED: live", "candidates": len(cands), "kept": 0, "asked": 0}
    session, ask = TV.real_writer()
    gs = _guarded(steps, session)
    from coachlab import datasets as DS
    return TV.run(steps, cands, ask, gs, DS.rewrite_system(), dl_ts, max_rows=8 if smoke else TV.MAX_ROWS, stop=gs.stop)


def _judge_step(steps: C.Steps, ev: dict, dl_ts: float | None, smoke: bool) -> dict:
    from rw import judge as J, teacher_voice as TV
    from eval import baseline as B
    if ev.get("status") != "ok":
        print(f"judge: not run (evalgen {ev.get('status', 'not run')})")
        return {"status": f"SKIPPED: evalgen {ev.get('status', 'not run')}"}
    items = B.load_json(GATE)["items"]
    items = items[:10] if smoke else items
    outputs = J.load_outputs(steps.dir / J.OUTPUTS, items)
    if not outputs:
        return J.run(steps, items, outputs, None, None, dl_ts)
    if dl_ts and time.time() > _minus(dl_ts, JUDGE_MIN_LEFT_MIN):
        print(f"judge: under {JUDGE_MIN_LEFT_MIN} min left before the deadline: no writer started")
        return {"status": "SKIPPED: deadline", "n_items": len(items), "n": len(outputs), "k": 0, "cut": "deadline"}
    if C.live_fresh():
        print("judge: live use in the last 5 min: no writer started (SKIPPED: live)")
        return {"status": "SKIPPED: live", "n_items": len(items), "n": len(outputs), "k": 0, "cut": "live"}
    session, ask = TV.real_writer()
    gs = _guarded(steps, session)
    return J.run(steps, items, outputs, ask, gs, _minus(dl_ts, JUDGE_END_MARGIN_MIN), stop=gs.stop)


def step_ok(steps: C.Steps, name: str) -> bool:
    r = steps.get(name)
    return r is not None and r.get("status", "ok") == "ok"


def run(night: int, deadline: str | None, state_dir: Path, smoke: bool = False, date: str | None = None, capture_root: Path | None = None,
        hooks: dict | None = None) -> dict:
    hooks = hooks or {}
    steps = C.Steps(state_dir, date or C.night_date())
    dl = C.effective_deadline(C.parse_deadline(deadline))
    dl_ts = dl.timestamp() if dl else None
    print(f"rw cycle: deadline {dl:%H:%M}" if dl else "rw cycle: no deadline")
    steps.dir.mkdir(parents=True, exist_ok=True)
    ran = []

    if step_ok(steps, "data"):
        print("data: done (skip)")
    else:
        from rw import data as D
        info = hooks["data"](steps) if "data" in hooks else D.run(steps, GATE, capture_root or Path.home() / "vi/capture", smoke=smoke)
        steps.put("data", {"status": "ok", **info})
        ran.append("data")
    if step_ok(steps, "teacher") or step_ok(steps, "train"):
        print("teacher: done (skip)")
    else:
        try:
            if "teacher" in hooks:
                tv = hooks["teacher"](steps)
            else:
                tv = _teacher_step(steps, capture_root or Path.home() / "vi/capture", _minus(dl_ts, RESERVE_TRAIN_MIN + 5), smoke)
        except Exception as e:  # noqa: BLE001
            print(f"teacher: SKIPPED ({type(e).__name__})")
            tv = {"status": f"SKIPPED: error {type(e).__name__}", "kept": 0}
        steps.put("teacher", tv)
        ran.append("teacher")
        data = steps.get("data") or {}
        if tv.get("kept"):
            steps.put("data", {**data, "voice": int(data.get("voice", 0)) + tv["kept"], "total": int(data.get("total", 0)) + tv["kept"],
                               "voice_teacher": tv["kept"]})
    if step_ok(steps, "train"):
        print("train: done (skip)")
    else:
        rows = [json.loads(l) for l in (steps.dir / "train_rows.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        if "train" in hooks:
            res = hooks["train"](steps, rows)
        else:
            from rw import train_cycle as T
            res = T.train(rows, steps.dir, T.load_train_cfg(), _minus(dl_ts, RESERVE_TRAIN_MIN), max_steps=10 if smoke else None)
        steps.put("train", res)
        ran.append("train")
        print(f"train: status={res['status']} steps={res.get('steps_done')} min={res.get('minutes')} peak_mb={res.get('peak_vram_mb')}")
    train_res = steps.get("train")
    if step_ok(steps, "evalgen"):
        print("evalgen: done (skip)")
    else:
        if "evalgen" in hooks:
            ev = hooks["evalgen"](steps, train_res)
        else:
            from rw import evalgen as E, judge as J, train_cycle as T
            base = T.load_train_cfg().get("base_model")
            calls = None
            if train_res.get("status") == "ok" and train_res.get("adapter"):
                model, tok = E.load_pair(base or "", train_res["adapter"])
                calls = {"challenger": J.OutputRecorder(E.make_call(model, tok, True), steps.dir / J.OUTPUTS),
                         "champion": J.OutputRecorder(E.make_call(model, tok, False), steps.dir / AB.CHAMP_OUT)}
            ev = E.run(steps, train_res, GATE, 10 if smoke else None, _minus(dl_ts, RESERVE_EVAL_MIN), base_path=base, calls=calls)
            calls = model = tok = None
            _free_gpu()
        steps.put("evalgen", ev)
        ran.append("evalgen")
        from rw import decision as DC
        DC.decide(steps, night, state_dir, ab=AB.load_ab(steps.dir), smoke=smoke)
    if step_ok(steps, "judge"):
        print("judge: done (skip)")
    else:
        ev = steps.get("evalgen") or {}
        try:
            jr = hooks["judge"](steps, ev) if "judge" in hooks else _judge_step(steps, ev, dl_ts, smoke)
        except Exception as e:  # noqa: BLE001
            print(f"judge: SKIPPED ({type(e).__name__})")
            jr = {"status": f"SKIPPED: error {type(e).__name__}"}
        steps.put("judge", jr)
        if jr.get("status", "ok") == "ok":
            ran.append("judge")
    from rw import decision as DC
    rec = DC.decide(steps, night, state_dir, ab=AB.load_ab(steps.dir), smoke=smoke)
    steps.put("decision", {"status": "ok", "verdict": rec["verdict"]})
    ran.append("decision")
    return {"ran": ran, "verdict": rec["verdict"], "date": steps.date}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--night", type=int, required=True)
    ap.add_argument("--deadline", help="HH:MM today; training and generation stop there")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--state-dir", default=str(C.ROOT / "state"))
    ap.add_argument("--date", help="YYYYMMDD of the night start (default today)")
    ap.add_argument("--capture-root", default=str(Path.home() / "vi/capture"))
    a = ap.parse_args(argv)
    date = a.date or C.night_date()
    if a.dry_run:
        print(f"rw cycle plan: night={a.night} deadline={a.deadline} smoke={a.smoke} state={Path(a.state_dir) / 'rw' / date}")
        for i, s in enumerate(PLAN, 1):
            print(f"  {i}. {s} -> {s}.json" + {"teacher": "  (27B targets for voice rows, before train)",
                                                  "judge": "  (27B meaning-kept veto, after eval)"}.get(s, ""))
        print(f"  decision file: {Path(a.state_dir) / 'decisions' / (date + '-rw.json')}; promote_enabled=false")
        return 0
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    r = run(a.night, a.deadline, Path(a.state_dir), a.smoke, date, Path(a.capture_root))
    print(f"rw cycle: verdict={r['verdict']} ran={','.join(r['ran'])}")
    return 3 if r["verdict"] == "error" else 0


if __name__ == "__main__":
    sys.exit(main())
