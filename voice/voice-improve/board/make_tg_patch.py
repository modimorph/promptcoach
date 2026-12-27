#!/usr/bin/env python3
import argparse
import datetime as dt
import difflib
import sys
from pathlib import Path

REAL = Path.home() / "cluster/prompt-coach/lab/scheduler/mac_tg_summary.py"
OUT = Path(__file__).resolve().parent / "mac_tg_summary.voice.patch"
OLD1 = "               lambda: asr_lines(root, now)):\n"
NEW1 = "               lambda: asr_lines(root, now), lambda: voice_block()):\n"
OLD2 = "def _night_block(root, today, sched):\n"
NEW2 = '''def voice_block() -> list[str]:
    """V9: 3 voice model lines + 1 arms line from ~/cluster/voice-improve/board (numbers and ids only; never raises)"""
    try:
        sys.path.insert(0, str(Path.home() / "cluster/voice-improve/board"))
        import voice_lines
        return voice_lines.lines()
    except Exception as ex:
        return [f"Voice board: error {type(ex).__name__}"]


def _night_block(root, today, sched):
'''


def patched(src):
    assert src.count(OLD1) == 1 and src.count(OLD2) == 1, "mac_tg_summary.py changed: the hook no longer applies"
    return src.replace(OLD1, NEW1).replace(OLD2, NEW2)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    src = REAL.read_text()
    new = patched(src)
    OUT.write_text("".join(difflib.unified_diff(src.splitlines(True), new.splitlines(True), "mac_tg_summary.py", "mac_tg_summary.py")))
    print("wrote", OUT)
    if a.check:
        g = {"__file__": str(REAL), "__name__": "mac_tg_summary_patched"}
        sys.path.insert(0, str(REAL.parent.parent))
        try:
            import coachlab.week  # noqa: F401
        except ImportError:
            import types
            wk = types.ModuleType("coachlab.week")
            wk.load = lambda: (_ for _ in ()).throw(RuntimeError("stub"))
            sys.modules["coachlab.week"] = wk
            sys.modules.setdefault("coachlab", types.ModuleType("coachlab")).week = wk
        exec(compile(new, str(REAL), "exec"), g)
        msg = g["build_message"](g["ROOT"], dt.date.today(), test=True)
        print("\n".join(x for x in msg.splitlines() if x.startswith("Voice ")))
