#!/usr/bin/env python3
import argparse, json, os, subprocess, sys, time
from pathlib import Path

SILENT_S = 20 * 60


def newest_mtime(root: Path) -> float:
    best = 0.0
    for d in [root / "logs", root / "state" / "queue" / "runs"]:
        if not d.exists():
            continue
        for p in d.rglob("*"):
            try:
                if p.is_file():
                    best = max(best, p.stat().st_mtime)
            except OSError:
                pass
    return best


def gpu_util() -> int:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=20).stdout
        return int(out.split()[0])
    except Exception:
        return 0


def decide(now: float, newest: float, live_age: float | None, util: int, finished: bool, in_window: bool, alerted_at: float | None):
    if finished or not in_window:
        return "ok", "finished or outside the window"
    if live_age is not None and live_age < 600:
        return "quiet", "live use (paused on purpose)"
    if util > 5:
        return "ok", f"gpu busy {util}%"
    if newest and now - newest < SILENT_S:
        return "ok", f"log {int(now - newest)} s old"
    if alerted_at and now - alerted_at < 3 * 3600:
        return "quiet", "already alerted"
    return "alert", (f"queue silent {int((now - newest) / 60)} min" if newest else "no queue files found")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/mnt/c/cluster/voice-improve")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--now", default=None)
    a = ap.parse_args(argv)
    root = Path(a.root)
    now = time.time() if not a.now else float(a.now)
    lt = time.localtime(now)
    hm = lt.tm_hour * 60 + lt.tm_min
    in_window = 1075 <= hm < 1430
    flag = root / "state" / "live.flag"
    live_age = now - flag.stat().st_mtime if flag.exists() else None
    runs = sorted((root / "state" / "queue" / "runs").glob("*/state.json")) if (root / "state" / "queue" / "runs").exists() else []
    finished = False
    if runs:
        try:
            st = json.loads(runs[-1].read_text())
            finished = bool(st.get("finished")) and time.strftime("%Y%m%d", lt) == st.get("period")
        except Exception:
            pass
    sf = root / "state" / "watchdog.json"
    try:
        wd = json.loads(sf.read_text())
    except Exception:
        wd = {}
    action, why = decide(now, newest_mtime(root), live_age, gpu_util(), finished, in_window, wd.get("alerted_at"))
    print(f"watchdog {time.strftime('%F %T', lt)}: {action} ({why})")
    if action == "alert":
        msg = f"voice-improve watchdog: {why}. Queue log and GPU are quiet. Check: ssh pc, C:\\cluster\\voice-improve\\logs. No action taken."
        if a.dry_run:
            print("dry run: would send:", msg)
        else:
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "power"))
            try:
                import tg_send
                print("telegram:", tg_send.send(msg)[1])
            except Exception as e:
                print("telegram failed:", type(e).__name__)
            wd["alerted_at"] = now
            sf.parent.mkdir(parents=True, exist_ok=True)
            sf.write_text(json.dumps(wd))
    return 0


if __name__ == "__main__":
    sys.exit(main())
