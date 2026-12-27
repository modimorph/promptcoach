#!/usr/bin/env python3
import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "queue"))
import checks as C  # noqa: E402
import run as qrun  # noqa: E402
import tg_send  # noqa: E402

LOGDIR = Path("/mnt/c/cluster/voice-improve/logs")


def shutdown_now(cmd: list[str]) -> int:
    return subprocess.run(cmd, timeout=60).returncode


def decide_and_act(cfg, pcfg, state, ctx, dry: bool, tg: bool, log, sender=tg_send.send, shut=shutdown_now) -> dict:
    res = C.run_all(ctx)
    for r in res:
        log(f"check {r['check']}: {'PASS' if r['ok'] else 'FAIL'} - {r['why']}")
    failed = [r for r in res if not r["ok"]]
    overrun = bool((state.get("overrun") or {}).get("entered"))
    out = {"checks": res, "overrun": overrun, "dry_run": dry, "action": "none"}
    send = (lambda t: sender(t, dry=not tg)) if dry else sender
    if not failed:
        cmd = list(pcfg["shutdown"]["command"])
        if dry:
            out["action"] = "would_shutdown"
            log("DRY RUN: all 8 checks pass; would call: " + " ".join(cmd[:4]) + " /c \"" + cmd[-1] + "\" (not called)")
            ok, info = send("voice-improve [dry run]: all 8 checks pass; a real run would shut down in 5 min.")
        else:
            ok, info = send("voice-improve: all 8 checks pass. Shutting down in 5 min. Cancel: ssh pc \"shutdown /a\"")
            log(f"telegram: {info}")
            rc = shut(cmd)
            out["action"] = f"shutdown rc={rc}"
            log(f"shutdown.exe called, rc={rc}")
            return out
        log(f"telegram: {info}")
        return out
    names = ", ".join(r["check"] + " (" + r["why"] + ")" for r in failed)
    out["action"] = "no_shutdown"
    if not overrun and not dry:
        log("no overrun this run: no shutdown, no message (normal night)")
        return out
    ok, info = send(f"voice-improve{' [dry run]' if dry else ''}: no shutdown. Failing: {names}"[:3900])
    log(f"telegram: {info}")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", help="queue state.json of this run")
    ap.add_argument("--config")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--tg", action="store_true", help="dry run: also send the Telegram text (marked [dry run])")
    ap.add_argument("--fake-now", help="HH:MM: dry run only, evaluate checks 2-3 at this time")
    ap.add_argument("--fake-overrun", action="store_true", help="dry run only: pretend the run entered overrun")
    ap.add_argument("--supervised", action="store_true")
    a = ap.parse_args(argv)
    if (a.fake_now or a.fake_overrun) and not a.dry_run:
        ap.error("--fake-now/--fake-overrun need --dry-run")
    cfg = qrun.load_config(a.config)
    pcfg = C.load_pcfg()
    state = json.loads(Path(a.state).read_text()) if a.state and Path(a.state).exists() else {}
    now = dt.datetime.now(qrun.tz(cfg))
    if a.fake_now:
        now = qrun.hm(now, a.fake_now)
    if a.fake_overrun:
        state = {**state, "overrun": {"entered": True, "at": "fake (dry run)"}}
    LOGDIR.mkdir(parents=True, exist_ok=True) if LOGDIR.parent.exists() else None
    logf = (LOGDIR if LOGDIR.exists() else HERE) / f"power-{dt.date.today():%Y-%m-%d}.log"

    def log(msg):
        line = f"{dt.datetime.now(qrun.tz(cfg)).isoformat(timespec='seconds')} {'[dry] ' if a.dry_run else ''}{msg}"
        print(line, flush=True)
        with open(logf, "a") as f:
            f.write(line + "\n")

    log(f"after_run start; state={a.state or '-'}; checks evaluated at {now:%H:%M}; shutdown.enabled={cfg['shutdown']['enabled']}")
    ctx = C.gather(cfg, pcfg, state, now)
    if a.supervised:
        for r in C.run_all(ctx):
            log(f"check {r['check']}: {'PASS' if r['ok'] else 'FAIL'} - {r['why']}")
        cmd = list(pcfg["shutdown"]["command"])
        cmd[cmd.index("/t") + 1] = str(pcfg["shutdown"]["supervised_timeout_s"])
        conf = os.environ.get("VI_SUPERVISED_CONFIRM", "")
        if not conf:
            print("Type SHUTDOWN to call: " + " ".join(cmd[:4]) + " (cancel later with: shutdown /a)")
            conf = sys.stdin.readline().strip()
        if conf != "SHUTDOWN":
            log("supervised: not confirmed, nothing called")
            return 1
        rc = shutdown_now(cmd)
        log(f"supervised: shutdown.exe /t {cmd[cmd.index('/t') + 1]} called, rc={rc}")
        return rc
    out = decide_and_act(cfg, pcfg, state, ctx, a.dry_run, a.tg, log)
    if a.state:
        try:
            Path(a.state).with_name("power_checks.json").write_text(json.dumps(out, indent=1, default=str))
        except OSError:
            pass
    log(f"after_run end: {out['action']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
