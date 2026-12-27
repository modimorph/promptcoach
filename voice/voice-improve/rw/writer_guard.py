#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path


def parent_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def fresh(flag: str, fresh_s: float, now: float | None = None) -> bool:
    try:
        return (now or time.time()) - os.path.getmtime(flag) < fresh_s
    except OSError:
        return False


def loop(flag: str, fresh_s: float, marker: Path, parent: int, stop_cmd: list[str], poll_s: float = 5, max_s: float = 3 * 3600) -> str:
    t0 = time.time()
    while time.time() - t0 < max_s:
        if not parent_alive(parent):
            return "parent gone"
        if fresh(flag, fresh_s):
            Path(marker).write_text(f"{time.time():.0f}\n")
            try:
                subprocess.run(stop_cmd, capture_output=True, timeout=120)
            except Exception:  # noqa: BLE001
                pass
            return "live: writer stopped"
        time.sleep(poll_s)
    return "max time"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--flag", required=True)
    ap.add_argument("--fresh-s", type=float, default=120)
    ap.add_argument("--marker", required=True)
    ap.add_argument("--parent", type=int, required=True)
    ap.add_argument("--poll-s", type=float, default=5)
    ap.add_argument("stop_cmd", nargs=argparse.REMAINDER)
    a = ap.parse_args(argv)
    cmd = a.stop_cmd[1:] if a.stop_cmd[:1] == ["--"] else a.stop_cmd
    print(f"writer_guard: {loop(a.flag, a.fresh_s, Path(a.marker), a.parent, cmd, a.poll_s)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
