#!/usr/bin/env python3
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boardlib as BL  # noqa: E402


def lines(board_dir=None):
    d = Path(board_dir or BL.BOARD)
    try:
        base, aa, rows = BL.load_json(d / "baselines.json"), BL.load_json(d / "aa.json"), BL.load_results(d / "results.jsonl")
        return BL.voice_lines(base, aa, rows) + [BL.arms_line(rows)]
    except Exception as ex:
        return [f"Voice board: error {type(ex).__name__}"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--dir")
    a = ap.parse_args()
    print("\n".join(lines(a.dir)))
