#!/usr/bin/env python3
import argparse
import datetime
import json
import os
import pathlib
import shutil
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import lineage  # noqa: E402


def run(root, audio_days=30, text_days=90, today=None, dry=False):
    root = pathlib.Path(root)
    today = today or datetime.date.today()
    purged, n_audio, n_text = [], 0, 0
    raw = root / "raw"
    for d in sorted(raw.glob("????-??-??")) if raw.exists() else []:
        try:
            age = (today - datetime.date.fromisoformat(d.name)).days
        except ValueError:
            continue
        if age > audio_days:
            for sub in ("asr", "tts"):
                for f in (d / sub).glob("*.vi") if (d / sub).exists() else []:
                    purged.append(f.name.split(".")[0])
                    n_audio += 1
                    if not dry:
                        f.unlink()
        if age > text_days:
            n_text += 1
            if not dry:
                shutil.rmtree(d, ignore_errors=True)
    ud = root / "utt"
    for f in sorted(ud.glob("????-??-??.jsonl.vi")) if ud.exists() else []:
        if (today - datetime.date.fromisoformat(f.name[:10])).days > text_days:
            n_text += 1
            if not dry:
                f.unlink()
    held = lineage.holding(purged, root) if purged else []
    rep = {"t": datetime.datetime.now().isoformat(timespec="seconds"), "dry": dry, "audio_files": n_audio,
           "text_days_removed": n_text, "artefacts_still_holding_purged": held}
    if not dry:
        fd = os.open(str(root / "purge_report.jsonl"), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a") as h:
            h.write(json.dumps(rep) + "\n")
    return rep


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--audio-days", type=int, default=30)
    ap.add_argument("--text-days", type=int, default=90)
    ap.add_argument("--root", default=str(pathlib.Path.home() / "vi" / "capture")); ap.add_argument("--today")
    a = ap.parse_args()
    print(json.dumps(run(a.root, a.audio_days, a.text_days, datetime.date.fromisoformat(a.today) if a.today else None, a.dry_run)))
