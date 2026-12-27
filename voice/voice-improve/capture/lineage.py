#!/usr/bin/env python3
import argparse
import hashlib
import json
import os
import pathlib
import sys
import time

ROOT = pathlib.Path(os.environ.get("VI_CAPTURE", str(pathlib.Path.home() / "vi" / "capture")))


def _f(root=None):
    return pathlib.Path(root or ROOT) / "lineage.jsonl"


def add(kind, id, utts, shas=(), note="", root=None):
    f = _f(root)
    f.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    row = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "kind": kind, "id": id, "utts": sorted(set(utts)),
           "audio_sha256": sorted(set(shas)), "note": note}
    fd = os.open(str(f), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a") as h:
        h.write(json.dumps(row) + "\n")
    return row


def rows(root=None):
    f = _f(root)
    return [json.loads(x) for x in f.read_text().splitlines() if x.strip()] if f.exists() else []


def holding(utts, root=None):
    u = set(utts)
    return [{"kind": r["kind"], "id": r["id"], "n_held": len(u & set(r["utts"]))} for r in rows(root) if u & set(r["utts"])]


def audio_sha(utt, box, root=None):
    for p in sorted((pathlib.Path(root or ROOT) / "raw").glob(f"*/asr/{utt}.flac.vi")):
        return hashlib.sha256(box.read_file(p)).hexdigest()
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["add", "holding"])
    ap.add_argument("--kind"); ap.add_argument("--id"); ap.add_argument("--utts"); ap.add_argument("--sha"); ap.add_argument("--note", default="")
    a = ap.parse_args()
    u = [x.strip() for x in pathlib.Path(a.utts).read_text().splitlines() if x.strip()]
    if a.cmd == "add":
        s = [x.strip() for x in pathlib.Path(a.sha).read_text().splitlines()] if a.sha else []
        print(json.dumps({k: v for k, v in add(a.kind, a.id, u, s, a.note).items() if k != "utts"}))
    else:
        print(json.dumps(holding(u)))


if __name__ == "__main__":
    main()
