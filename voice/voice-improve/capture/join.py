#!/usr/bin/env python3
import argparse
import collections
import datetime
import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from vi_crypto import Box  # noqa: E402


def norm(t):
    return " ".join(str(t or "").lower().split())


def inbox_lines(root, box, inbox, pat):
    sealed = root / "inbox_sealed"
    for f in sorted(inbox.glob(pat)) if inbox.exists() else []:
        box.write_file(sealed / (f.name + ".vi"), f.read_bytes())
        f.unlink()
    for f in sorted(sealed.glob(pat + ".vi")) if sealed.exists() else []:
        yield f.name[:-3], box.read_file(f).decode().splitlines()


def build(root, date, box, inbox=None):
    root = pathlib.Path(root)
    inbox = pathlib.Path(inbox or os.environ.get("VI_INBOX", "/mnt/c/cluster/voice-improve/inbox"))
    day = root / "raw" / date
    asr = {r["utt"]: r for r in box.read_jsonl(day / "asr.jsonl.vi")}
    rw = {r["utt"]: r for r in box.read_jsonl(day / "rw.jsonl.vi")}
    tts_all = box.read_jsonl(day / "tts.jsonl.vi")
    dropped = set((day / "dropped_utts.txt").read_text().split()) if (day / "dropped_utts.txt").exists() else set()
    tel, sig = {}, collections.defaultdict(list)
    for name, lines in inbox_lines(root, box, inbox, "telemetry-*.jsonl"):
        tag = name[len("telemetry-"):-len(".jsonl")]
        for ln in lines:
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            if r.get("type") == "utt" and str(r.get("epoch_asr_final") or "").startswith(("1", "2")):
                if datetime.date.fromtimestamp(r["epoch_asr_final"]).isoformat() == date:
                    tel[f"{tag}-{r['id']}"] = r
    for name, lines in inbox_lines(root, box, inbox, "signals-*.jsonl"):
        for ln in lines:
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            if r.get("utt"):
                sig[r["utt"]].append(r)
    by_text = collections.defaultdict(list)
    for u, r in rw.items():
        by_text[norm(r.get("output"))].append((r.get("t_epoch", 0), u))
    for u, r in tel.items():
        by_text[norm(r.get("spoken"))].append((r.get("epoch_asr_final", 0), u))
    tts = collections.defaultdict(list)
    for r in tts_all:
        u = r["utt"]
        if r.get("anon"):
            c = sorted(by_text.get(norm(r.get("text")), []), key=lambda x: abs(x[0] - r.get("t_epoch", 0)))
            u = c[0][1] if c else u
        tts[u].append(r)
    ids = set(tel) | set(rw) | set(asr) | set(tts)
    ids -= dropped
    rows = []
    for u in sorted(ids):
        src = (rw.get(u) or asr.get(u) or (tts.get(u) or [{}])[0]).get("src", "live")
        rows.append({"utt": u, "src": src, "tel": tel.get(u), "asr": asr.get(u), "rw": rw.get(u), "tts": tts.get(u, []),
                     "signals": sig.get(u, [])})
    expected_rw = [u for u, r in tel.items() if str(r.get("fallback", "")) != "start chunk (spoken at once)"
                   and not str(r.get("fallback", "")).startswith(("start", "strip", "empty", "stt_error"))]
    stats = {"date": date, "telemetry_utts": len(tel), "joined_rows": len(rows), "joined_from_telemetry": len(set(tel) & ids),
             "expected_rw": len(expected_rw), "with_rw": sum(1 for u in expected_rw if u in rw),
             "tts_matched": sum(1 for u in tel if u in tts), "dropped_nonhim_utts": len(dropped)}
    return rows, stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=datetime.date.today().isoformat())
    ap.add_argument("--root", default=str(pathlib.Path.home() / "vi" / "capture"))
    ap.add_argument("--stats", action="store_true")
    a = ap.parse_args()
    box = Box()
    rows, stats = build(a.root, a.date, box)
    out = pathlib.Path(a.root) / "utt" / f"{a.date}.jsonl.vi"
    out.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    out.write_text("".join(box.seal_line(r) + "\n" for r in rows))
    out.chmod(0o600)
    print(json.dumps(stats))


if __name__ == "__main__":
    main()
