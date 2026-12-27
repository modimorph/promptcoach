import argparse
import datetime as dt
import json
import random
import sys
from pathlib import Path

from . import splitter, store
from .verify import Player

KEYS = {"e": "E", "s": "S", "n": "N", "?": "?"}
HELP = "e=ASR error (you said the fix)  s=style (you said what ASR wrote)  n=format only  ?=unsure  r=replay  b=back  q=quit"


def make_sheet(r: Path, n: int = 100, seed: int = 7) -> list[dict]:
    spans = [s for s in store.read_jsonl(r / "data/asr/spans/latest.jsonl") if s.get("align") == "candidate"]
    pos = [s for s in spans if s.get("rule_a_core") == "asr_error"]
    neg = [s for s in spans if s.get("rule_a_core") != "asr_error"]
    rng = random.Random(seed)
    half = n // 2
    a = rng.sample(pos, min(half, len(pos)))
    b = rng.sample(neg, min(n - len(a), len(neg)))
    if len(a) + len(b) < n:
        rest = [s for s in pos if s not in a][: n - len(a) - len(b)]
        a += rest
    sheet = a + b
    rng.shuffle(sheet)
    store.write_json(r / "data/asr/label-sheet.json", {"made": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                                                       "span_ids": [s["span_id"] for s in sheet]})
    return sheet


def run(r: Path, ask=input, play=True) -> dict:
    sp = {s["span_id"]: s for s in store.read_jsonl(r / "data/asr/spans/latest.jsonl")}
    shp = r / "data/asr/label-sheet.json"
    ids = json.loads(shp.read_text())["span_ids"] if shp.exists() else [s["span_id"] for s in make_sheet(r)]
    done = {x["span_id"]: x["label"] for x in store.read_jsonl(r / "data/asr/span-labels.jsonl")}
    todo = [i for i in ids if i in sp and i not in done]
    if not todo:
        print(f"Nothing to label ({len(done)} labels). New spans come from the nightly splitter.")
        return {"labelled": 0, "total": len(done)}
    pl = Player() if play else None
    print(f"{len(todo)} span(s) to label. {HELP}")
    i, n = 0, 0
    try:
        while 0 <= i < len(todo):
            s = sp[todo[i]]
            print(f"\n[{i + 1}/{len(todo)}]  ...{s['left']} [{s['heard']}] {s['right']}...")
            print(f"   rewrite made it:  [{s['meant']}]")
            ap = store.audio_path(r, s["audio_ref"])
            if pl and ap.exists():
                pl.play(ap)
            k = ask("  > ").strip().lower()
            if k == "q":
                break
            if k == "r":
                continue
            if k == "b":
                i = max(0, i - 1); continue
            if k in KEYS:
                store.append_jsonl(r / "data/asr/span-labels.jsonl", {
                    "span_id": s["span_id"], "label": KEYS[k], "heard": s["heard"], "meant": s["meant"],
                    "ts": dt.datetime.now().astimezone().isoformat(timespec="seconds")})
                n += 1; i += 1; continue
            print("  " + HELP)
    finally:
        if pl:
            pl.close()
    labels = {x["span_id"]: x["label"] for x in store.read_jsonl(r / "data/asr/span-labels.jsonl")}
    print(f"\nsaved {n}; total labels {len(labels)}")
    if len(labels) >= 20:
        print(json.dumps(splitter.calibrate(list(sp.values()), labels), indent=1))
    return {"labelled": n, "total": len(labels)}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Hand-label splitter spans (B4 calibration).")
    ap.add_argument("--root")
    ap.add_argument("--new-sheet", action="store_true", help="draw a new stratified sheet of 100")
    ap.add_argument("-n", type=int, default=100)
    a = ap.parse_args(argv)
    r = store.root(a.root)
    if a.new_sheet:
        print(f"sheet: {len(make_sheet(r, a.n))} spans")
    run(r)
    return 0


if __name__ == "__main__":
    sys.exit(main())
