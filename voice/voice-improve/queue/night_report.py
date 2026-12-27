#!/usr/bin/env python3
import argparse
import datetime as dt
import glob
import json
import os
from pathlib import Path

VI = Path("/mnt/c/cluster/voice-improve")
NIGHT = "20261123"
SOURCES = [
    ("Rewriter (voice-improve rw cycle, 18:00 train + night eval)", [
        VI / f"state/rw/{NIGHT}/train.json", VI / f"state/rw/{NIGHT}/evalgen.json", VI / f"state/rw/{NIGHT}/judge.json",
        VI / f"state/decisions/{NIGHT}-rw.json"]),
    ("Rewriter (prompt-coach period p00004-202611231900)", ["COACH:p00004-202611231900"]),
    ("Rewriter (prompt-coach period p00003-202611221900, judge finish)", ["COACH:p00003-202611221900"]),
    ("ASR (Qwen3-ASR LoRA, pseudo labels)", [VI / f"state/asr/{NIGHT}/{n}.json" for n in ("segments", "pseudo", "train", "eval")]),
    ("TTS (VoxCPM2 LoRA)", [VI / f"state/tts/{NIGHT}/{n}.json" for n in ("prep", "train", "eval")]),
]
COACH_ROOTS = ["/mnt/c/cluster/prompt-coach/state/runs", os.path.expanduser("~/coach/state/runs"), "/mnt/c/cluster/prompt-coach/lab/state/runs"]


def flat(d, pre="", out=None, depth=0):
    out = {} if out is None else out
    if isinstance(d, dict) and depth < 3:
        for k, v in d.items():
            if k in ("log", "tail", "errors", "rows", "items", "open_reminders"):
                if isinstance(v, list):
                    out[pre + k] = f"[{len(v)} entries]"
                continue
            flat(v, f"{pre}{k}.", out, depth + 1)
    elif isinstance(d, (int, float, bool)) or d is None:
        out[pre[:-1]] = d
    elif isinstance(d, str):
        out[pre[:-1]] = d[:80]
    elif isinstance(d, list):
        out[pre[:-1]] = f"[{len(d)} entries]"
    return out


def coach_state(period: str):
    for r in COACH_ROOTS:
        p = Path(r) / period / "state.json"
        if p.exists():
            return p
    hits = glob.glob(f"/mnt/c/cluster/prompt-coach/**/runs/{period}/state.json", recursive=True)
    return Path(hits[0]) if hits else None


def section(title, paths):
    lines = [f"## {title}", ""]
    for p in paths:
        if isinstance(p, str) and p.startswith("COACH:"):
            p = coach_state(p.split(":", 1)[1]) or Path(p)
        p = Path(p)
        if not p.exists():
            lines.append(f"- `{p}`: missing")
            continue
        try:
            d = json.loads(p.read_text())
        except Exception as e:  # noqa: BLE001
            lines.append(f"- `{p}`: unreadable ({type(e).__name__})")
            continue
        f = flat(d)
        lines.append(f"- `{p}` ({dt.datetime.fromtimestamp(p.stat().st_mtime):%H:%M}):")
        for k, v in list(f.items())[:40]:
            lines.append(f"  - {k}: {v}")
    return lines + [""]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(VI / "reports/report-voice-training-20261124.md"))
    a = ap.parse_args(argv)
    st_p = VI / f"state/night/{NIGHT}/state.json"
    st = json.loads(st_p.read_text()) if st_p.exists() else {"stages": {}}
    L = [f"# Voice training night 23-24 Nov 2026: report", "",
         f"Written {dt.datetime.now().astimezone():%F %H:%M %z} by queue/night_report.py on the PC. Numbers only. No promotion was done.", "",
         "| Stage | State | Attempts | Start | End | rc |", "|---|---|---|---|---|---|"]
    for k, v in st["stages"].items():
        L.append(f"| {k} | {v.get('state')} | {v.get('attempts')} | {str(v.get('start', '-'))[11:16]} | {str(v.get('end', '-'))[11:16]} | {v.get('rc')} |")
    L += ["", f"Driver runs: {st.get('runs')}. Voice actions: {len(st.get('voice', []))}. Live pause minutes: {st.get('live_pause_min', 0)}.", ""]
    for title, paths in SOURCES:
        L += section(title, paths)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text("\n".join(L) + "\n")
    print(f"report written: {a.out} ({len(L)} lines)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
