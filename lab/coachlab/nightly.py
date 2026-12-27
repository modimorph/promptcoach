from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import config as C
from . import guard as G
from .ledger import Ledger


def period_id(cfg: dict, now: dt.datetime) -> str:
    anchor = dt.datetime.fromisoformat(cfg["period"]["anchor"])
    k = int((now - anchor).total_seconds() // (float(cfg["period"]["hours"]) * 3600))
    start = anchor + dt.timedelta(hours=k * float(cfg["period"]["hours"]))
    return f"p{k:05d}-{start.strftime('%Y%m%d%H%M')}"


def run_period(cfg: dict, now: dt.datetime, grace_min: int = 30) -> str:
    ws, _ = G.window_bounds(cfg["period"]["train_window"], now)
    if now < ws <= now + dt.timedelta(minutes=grace_min):
        return period_id(cfg, ws)
    return period_id(cfg, now)


@dataclass
class Ctx:
    cfg: dict
    period: str
    run_dir: Path
    ledger: Ledger
    deadline: dt.datetime
    train_deadline: dt.datetime
    state: dict = field(default_factory=dict)
    log: Callable = print
    now: Callable = None


@dataclass
class Stage:
    name: str
    fn: Callable
    gpu: bool = False
    always: bool = False


class Locked(RuntimeError):
    pass


def _save(ctx: Ctx):
    p = ctx.run_dir / "state.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(ctx.state, indent=1, default=str))
    os.replace(tmp, p)


def acquire_lock(run_dir: Path, stale_s: int = 6 * 3600) -> Path:
    lk = run_dir / "lock"
    run_dir.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(lk, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return lk
    except FileExistsError:
        age = time.time() - lk.stat().st_mtime
        pid = int(lk.read_text() or 0)
        alive = False
        try:
            os.kill(pid, 0)
            alive = True
        except Exception:
            pass
        if alive and age < stale_s:
            raise Locked(f"period run already active (pid {pid})")
        lk.unlink()
        return acquire_lock(run_dir, stale_s)


def run(cfg: dict, stages: list[Stage], now: dt.datetime | None = None, period: str | None = None,
        log=None, guard_wait=None, now_fn=None) -> dict:
    now_fn = now_fn or (lambda: dt.datetime.now(G.tz()))
    now = now or now_fn()
    period = period or run_period(cfg, now)
    state_dir = C.P(cfg["paths"]["state_dir"])
    run_dir = state_dir / "runs" / period
    lines = []

    def _log(msg):
        s = f"{now_fn().isoformat(timespec='seconds')} {msg}"
        lines.append(s)
        (log or print)(s)
        run_dir.mkdir(parents=True, exist_ok=True)
        with open(run_dir / "nightly.log", "a") as f:
            f.write(s + "\n")

    lock = acquire_lock(run_dir)
    try:
        ws, we = G.window_bounds(cfg["period"]["train_window"], now)
        ctx = Ctx(cfg, period, run_dir, Ledger(state_dir), we, we - dt.timedelta(minutes=int(cfg["period"]["eval_reserve_min"])),
                  log=_log, now=now_fn)
        sp = run_dir / "state.json"
        ctx.state = json.loads(sp.read_text()) if sp.exists() else {"period": period, "done": {}, "attempts": 0}
        ctx.state["attempts"] += 1
        _save(ctx)
        rem = ctx.ledger.open_reminders()
        _log(f"period {period}; attempt {ctx.state['attempts']}; window ends {we.isoformat(timespec='minutes')}")
        _log(f"OPEN REMINDERS: {len(rem)}" + "".join(f"\n  - {e['id']}: {e['decision']} ({', '.join(e['failing']) or e.get('note','')})" for e in rem))
        ctx.state["open_reminders"] = [e["id"] for e in rem]
        gw = guard_wait or (lambda c: G.wait_clear(c.cfg, c.deadline, log=c.log))
        halted = False
        for st in stages:
            if st.name in ctx.state["done"]:
                _log(f"skip {st.name} (done)")
                if ctx.state["done"][st.name].get("stop_period"):
                    halted = True
                continue
            if halted and not st.always:
                continue
            if st.gpu:
                if now_fn() >= ctx.deadline:
                    _log(f"stop before {st.name}: window deadline passed")
                    ctx.state["stopped"] = f"deadline before {st.name}"
                    halted = True
                    _save(ctx)
                    continue
                ok, why = gw(ctx)
                if not ok:
                    _log(f"stop before {st.name}: guard not clear ({why})")
                    ctx.state["stopped"] = f"guard: {why}"
                    halted = True
                    _save(ctx)
                    continue
            _log(f"start {st.name}")
            t0 = time.time()
            try:
                res = st.fn(ctx) or {}
            except Exception as e:
                ctx.state.setdefault("errors", []).append({"stage": st.name, "error": f"{type(e).__name__}: {e}"[:500]})
                _log(f"FAIL {st.name}: {type(e).__name__}: {e}\n{traceback.format_exc(limit=3)}")
                _save(ctx)
                raise
            ctx.state["done"][st.name] = {"sec": round(time.time() - t0, 1), **res}
            _log(f"done {st.name} in {time.time() - t0:.1f}s: {json.dumps(res, default=str)[:300]}")
            _save(ctx)
            if res.get("stop_period"):
                _log(f"stage {st.name} ended the period early: {res.get('why', '')}")
                ctx.state["stopped"] = f"{st.name}: {res.get('why', '')}"
                halted = True
        if halted:
            _save(ctx)
            return ctx.state
        ctx.state["finished"] = True
        _save(ctx)
        return ctx.state
    finally:
        lock.unlink(missing_ok=True)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "period"])
    ap.add_argument("--config")
    ap.add_argument("--period")
    ap.add_argument("--max-attempts", type=int, default=3)
    a = ap.parse_args(argv)
    cfg = C.load(a.config)
    if a.cmd == "period":
        print(run_period(cfg, dt.datetime.now(G.tz())))
        return 0
    from . import pc_stages
    period = a.period or run_period(cfg, dt.datetime.now(G.tz()))
    try:
        st = run(cfg, pc_stages.STAGES, period=period)
    except Locked as e:
        print(f"locked: {e}")
        return 3
    except Exception as e:
        record_failure(cfg, period, e, a.max_attempts)
        return 5
    return 0 if st.get("finished") else 4


def record_failure(cfg: dict, period: str, err: Exception, max_attempts: int):
    state_dir = C.P(cfg["paths"]["state_dir"])
    sp = state_dir / "runs" / period / "state.json"
    st = json.loads(sp.read_text()) if sp.exists() else {"attempts": max_attempts}
    L = Ledger(state_dir)
    if st.get("attempts", 0) >= max_attempts and not L.decided(period):
        stage = (st.get("errors") or [{}])[-1].get("stage", "?")
        L.append({"type": "decision", "id": f"{period}-error", "period": period, "arm": None, "decision": "error",
                  "failing": [stage], "gates": {}, "addresses": [], "note": f"{type(err).__name__}: {err}"[:300]})


if __name__ == "__main__":
    sys.exit(main())
