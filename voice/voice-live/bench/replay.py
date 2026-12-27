#!/usr/bin/env python3
"""Replay a recorded microphone file through the real voice pipeline offline, then compute the turn-taking score."""
import argparse
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
import time

import soundfile as sf

HOME = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "bench"))
import turn_score  # noqa: E402

PY = str(HOME / ".venv/bin/python")
LOCK = HOME / "stream/.selftest.lock"
DEFAULT_RECS = ["18-04-08", "18-46-53", "18-48-33", "18-50-07", "18-51-06", "19-59-06", "20-00-04", "20-01-04",
                "20-01-25", "20-01-57"]


def live_session_up():
    out = subprocess.run(["ps", "-Ao", "command"], capture_output=True, text=True).stdout
    return [l for l in out.splitlines() if "live/live.py" in l and "--in " not in l
            and l.split()[0].lower().endswith(("python", "python3", "python3.11"))]


def rec_dir(name):
    p = pathlib.Path(name)
    if p.is_dir():
        return p
    return HOME / "sessions" / (name if name.startswith("2026") else f"2026-11-21_{name}")


def run_one(mode, rec, run, extra, timeout_pad=60):
    run.mkdir(parents=True, exist_ok=True)
    preset, _, hear = mode.partition("+")
    cmd = [PY, str(HOME / "live/live.py"), "--preset", preset, "--in", str(rec / "mic.wav"), "--out",
           f"file:{run / 'out.wav'}", "--mode", "LIVE", "--panel-hosts", "", "--session-dir", str(run)]
    if hear:
        cmd += ["--hear", hear]
    cmd += shlex.split(extra)
    dur = sf.info(str(rec / "mic.wav")).duration
    t0 = time.time()
    with open(run / "run.log", "w") as f:
        f.write(" ".join(shlex.quote(c) for c in cmd) + "\n")
        f.flush()
        try:
            subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, timeout=dur + timeout_pad, cwd=str(HOME))
        except subprocess.TimeoutExpired:
            f.write("TIMEOUT\n")
    log = (run / "run.log").read_text()
    m = re.search(r"log=(\S+chunks-\S+\.jsonl)", log)
    if m:
        ct = pathlib.Path(m.group(1).replace("chunks-", "chunktimes-"))
        if ct.exists():
            shutil.copy(ct, run / "chunktimes.jsonl")
    return time.time() - t0


def pooled(rows):
    def p(v, q):
        return turn_score.pct(v, q)
    ef = [x for r in rows for x in r["eos_first_audio"]]
    el = [x for r in rows for x in r["eos_last_chunk"]]
    keys = ["overlap_s", "overlap_events", "starts_in_speech", "fragments", "false_turn_ends", "bargein_stops",
            "chunk_mid", "eos_missed", "eos_held", "units", "chunks", "turn_ends"]
    tot = {k: round(sum(r[k] for r in rows), 2) for k in keys}
    tot.update(rec="ALL", seconds=round(sum(r["seconds"] for r in rows), 1),
               max_false_turn_ends=max((r["false_turn_ends"] for r in rows), default=0),
               eos_first_p50=p([x for x in ef if x is not None], 50), eos_first_p90=p([x for x in ef if x is not None], 90), eos_last_p50=p(el, 50), eos_last_p90=p(el, 90),
               n_eos=len(ef),
               stage_rw_p50=p([r["stages_p50"]["rw"] for r in rows], 50),
               stage_tts_p50=p([r["stages_p50"]["tts"] for r in rows], 50))
    tot["pass"] = bool(tot["overlap_events"] == 0 and tot["fragments"] == 0 and tot["max_false_turn_ends"] <= 1
                       and tot["eos_first_p50"] is not None and tot["eos_first_p50"] <= 1.5
                       and tot["eos_first_p90"] is not None and tot["eos_first_p90"] <= 2.5)
    return tot


def table(rows, tot, title):
    h = ("| rec | s | overlap s | overlap ev | starts in speech | fragments | false turn-ends | barge stops | "
         "chunk mid | EoS->audio p50 | p90 | missed |")
    lines = [f"### {title}", "", h, "|" + "---|" * 12]
    for r in rows + [tot]:
        ef = r.get("eos_first_audio")
        p50 = turn_score.pct(ef, 50) if ef is not None else r.get("eos_first_p50")
        p90 = turn_score.pct(ef, 90) if ef is not None else r.get("eos_first_p90")
        ft = r["false_turn_ends"] if r["rec"] != "ALL" else f"{r['false_turn_ends']} (max {r['max_false_turn_ends']})"
        lines.append(f"| {r['rec'][-8:]} | {r['seconds']} | {r['overlap_s']} | {r['overlap_events']} | "
                     f"{r['starts_in_speech']} | {r['fragments']} | {ft} | {r['bargein_stops']} | {r['chunk_mid']} | "
                     f"{p50} | {p90} | {r['eos_missed']} |")
    lines.append("")
    lines.append(f"pass bar (0 overlap events, 0 fragments, false turn-ends <= 1 per rec, p50 <= 1.5 s, p90 <= 2.5 s): "
                 f"**{'PASS' if tot['pass'] else 'FAIL'}**")
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mode", default="turn", help="live.py preset, optionally +pauses")
    p.add_argument("--recs", default="", help="comma list of session names (HH-MM-SS or full dir); default: 10 recordings")
    p.add_argument("--tag", default=time.strftime("%H%M"))
    p.add_argument("--extra", default="", help="extra live.py flags, one quoted string")
    p.add_argument("--turn-s", type=float, default=1.5, help="reference turn end = his silence of at least this long")
    p.add_argument("--rescore", default="", help="score an existing bench/runs/<dir> again, no replay")
    p.add_argument("--force", action="store_true", help="run even while a live session is up")
    a = p.parse_args()

    recs = [rec_dir(r) for r in (a.recs.split(",") if a.recs else DEFAULT_RECS)]
    root = pathlib.Path(a.rescore) if a.rescore else HOME / "bench/runs" / f"{a.tag}_{a.mode.replace('+', '-')}"
    if not a.rescore:
        up = live_session_up()
        if up and not a.force:
            sys.exit("a live session is running (" + up[0][:80] + "); replays would compete for CPU. Use --force.")
        while True:
            try:
                LOCK.mkdir()
                break
            except FileExistsError:
                print("waiting for", LOCK, flush=True)
                time.sleep(5)
    rows = []
    ours = set()
    def his_log_active():
        logs = [f for f in (HOME / "logs").glob("chunks-*.jsonl") if f.name not in ours]
        return any(time.time() - f.stat().st_mtime < 90 for f in logs)
    try:
        for rec in recs:
            run = root / rec.name
            while not a.rescore and a.force and live_session_up() and his_log_active():
                print("[replay] live session active: waiting", flush=True)
                time.sleep(30)
            if not a.rescore:
                if run.exists():
                    shutil.rmtree(run)
                secs = run_one(a.mode, rec, run, a.extra)
                m_ = re.search(r"log=\S+/(chunks-\S+\.jsonl)", (run / "run.log").read_text())
                if m_:
                    ours.add(m_.group(1))
                print(f"[replay] {rec.name} {a.mode} {secs:.0f} s", flush=True)
            try:
                r = turn_score.score(run, rec, a.turn_s)
            except Exception as e:
                print(f"[score] {rec.name} failed: {type(e).__name__}: {e}", flush=True)
                continue
            (run / "score.json").write_text(json.dumps(r, indent=1))
            rows.append(r)
            print(json.dumps({k: r[k] for k in ("rec", "overlap_s", "overlap_events", "starts_in_speech", "fragments",
                                                "false_turn_ends", "bargein_stops", "eos_first_audio")}), flush=True)
    finally:
        if not a.rescore:
            try:
                LOCK.rmdir()
            except OSError:
                pass
    tot = pooled(rows)
    root.mkdir(parents=True, exist_ok=True)
    (root / "summary.json").write_text(json.dumps({"mode": a.mode, "extra": a.extra, "rows": rows, "all": tot}, indent=1))
    md = table(rows, tot, f"{root.name}: mode {a.mode} {a.extra}".strip())
    (root / "summary.md").write_text(md + "\n")
    print(md)


if __name__ == "__main__":
    main()
