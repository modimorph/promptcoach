#!/usr/bin/env python3
import argparse
import hashlib
import io
import json
import os
import pathlib
import re
import sys
import time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "capture"))
from vi_crypto import Box, load_key  # noqa: E402

DEF_INBOX = pathlib.Path("/mnt/c/cluster/voice-improve/inbox/mic")
DEF_ROOT = pathlib.Path.home() / "vi" / "capture"
MIN_SAMPLES = 8000


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def bump(day_dir, **inc):
    f = day_dir / "mic_counts.json"
    try:
        c = json.loads(f.read_text()) if f.exists() else {}
    except Exception:
        c = {}
    for k, v in inc.items():
        c[k] = c.get(k, 0) + v
    day_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    f.write_text(json.dumps(c))


def process(tag, flac, mpath, root, box, filt):
    import numpy as np
    import soundfile as sf
    try:
        m = json.loads(mpath.read_text())
    except Exception:
        return {"status": "bad_manifest", "delete": True}
    day = re.match(r"(\d{4}-\d{2}-\d{2})", tag)
    dd = root / "raw" / (day.group(1) if day else time.strftime("%Y-%m-%d"))
    if (root / "private.flag").exists():
        bump(dd, mic_dropped_private=1)
        return {"status": "dropped_private", "delete": True}
    if sha256(flac) != m.get("sha256") or flac.stat().st_size != m.get("bytes"):
        return {"status": "bad_hash", "delete": True}
    if (dd / "mic" / f"{tag}.done").exists():
        return {"status": "kept", "kept": 0, "dropped": 0, "delete": True, "note": "already_done"}
    if filt is None or filt.ref is None or filt.thr is None:
        return {"status": "filter_unavailable", "delete": False}
    a, sr = sf.read(str(flac), dtype="float32", always_2d=True)
    a = a.mean(axis=1)
    if sr != 16000:
        return {"status": "bad_sr", "delete": True}
    kept, dropped, secs_kept, rows = 0, 0, 0.0, []
    for i, sg in enumerate(m.get("segments", [])):
        s0 = int(round(float(sg["start"]) * 16000))
        x = a[s0:s0 + int(round(float(sg["secs"]) * 16000))]
        sc = None
        if len(x) >= MIN_SAMPLES:
            try:
                sc = filt.score(x)
            except Exception:
                sc = None
        if sc is None or sc < filt.thr:
            dropped += 1
            continue
        buf = io.BytesIO()
        sf.write(buf, x, 16000, format="FLAC", subtype="PCM_16")
        box.write_file(dd / "mic" / f"{tag}_{i:03d}.flac.vi", buf.getvalue())
        rows.append({"utt": f"mic-{tag}-{i:03d}", "session": tag, "orig_start": sg.get("orig_start"), "secs": round(len(x) / 16000, 2),
                     "ecapa": round(sc, 4), "rms": round(float(np.sqrt(np.mean(x ** 2))), 5), "src": "mic_upload"})
        kept += 1
        secs_kept += len(x) / 16000
    for r in rows:
        box.append_jsonl(dd / "mic.jsonl.vi", r)
    (dd / "mic").mkdir(mode=0o700, parents=True, exist_ok=True)
    (dd / "mic" / f"{tag}.done").write_text("")
    bump(dd, mic_segments=len(m.get("segments", [])), mic_kept=kept, mic_dropped_nonhim=dropped, mic_bytes_in=int(m.get("bytes", 0)))
    return {"status": "kept" if kept else ("dropped_nonhim" if dropped else "no_segments_kept"),
            "kept": kept, "dropped": dropped, "secs_kept": round(secs_kept, 1), "delete": True}


def purge_mic(root, days=30, today=None):
    import datetime
    today = today or datetime.date.today()
    n = 0
    for d in sorted((pathlib.Path(root) / "raw").glob("????-??-??")):
        try:
            if (today - datetime.date.fromisoformat(d.name)).days > days:
                for f in (d / "mic").glob("*"):
                    f.unlink()
                    n += 1
        except (ValueError, FileNotFoundError):
            continue
    return n


def run(inbox, root, max_age_h=24, filt=None, box=None):
    inbox, root = pathlib.Path(inbox), pathlib.Path(root)
    results = {}
    if box is None:
        box = Box(load_key(create=False))
    if filt is None:
        from collector import Filter
        filt = Filter(box, root)
    for mpath in sorted(inbox.glob("*.json")):
        tag = mpath.stem
        flac = inbox / f"{tag}.flac"
        if not flac.exists():
            continue
        r = process(tag, flac, mpath, root, box, filt)
        if r.pop("delete", True):
            flac.unlink(missing_ok=True)
            mpath.unlink(missing_ok=True)
        results[tag] = r
    purge_mic(root)
    now = time.time()
    for f in inbox.glob("*"):
        try:
            if now - f.stat().st_mtime > max_age_h * 3600:
                f.unlink()
        except FileNotFoundError:
            pass
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inbox", default=str(DEF_INBOX))
    ap.add_argument("--root", default=str(DEF_ROOT))
    ap.add_argument("--max-age-h", type=float, default=24)
    a = ap.parse_args()
    res = run(a.inbox, a.root, a.max_age_h)
    print(json.dumps({"results": res}), flush=True)


if __name__ == "__main__":
    main()
