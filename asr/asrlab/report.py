import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from . import linkrate, store, verify


def mac_merge(r: Path) -> dict:
    p = r / "asr/reports/latest.json"
    rep = json.loads(p.read_text()) if p.exists() else {"date": dt.date.today().isoformat(), "status": "skipped",
                                                        "note": "no PC report"}
    lines = linkrate.parse_hs(linkrate.read_hs_console())
    hs_all = linkrate.persist_hs(r, lines) if lines else store.read_jsonl(r / "data/asr/hs-stt-lines.jsonl")
    b0 = linkrate.compute(r, hs_all)
    day = rep.get("date") or dt.date.today().isoformat()
    day_lines = [h for h in hs_all if h["code"] == 0 and h["chars"] > 0 and h["ts"][:10] == day]
    clips = [c for c in store.clips(r) if (c["ts"] or "")[:10] == day]
    mins = 0.0
    for c in clips:
        d = verify.duration(store.audio_path(r, c["audio_ref"]))
        mins += (d or 0) / 60
    rep["dictations"] = {"n": len(day_lines), "minutes": round(mins, 1)}
    rep["link"] = {"rate": b0["rate"], "event": b0["linked"], "orphan": b0["orphan"],
                   "missing_audio": b0["stt_events_missing_audio"], "not_seen": b0["not_staged"]}
    g = store.gold(r)
    rep["gold"] = {"verified": len(g), "heldout": sum(1 for x in g.values() if x.get("heldout")),
                   "to_verify": len(verify.queue(r, 10**6))}
    ev = r / "data/asr/evals/gold/report.json"
    if ev.exists():
        e = json.loads(ev.read_text()).get("arms", {}).get("base", {})
        rep["wer"] = {**(rep.get("wer") or {}), "personal": e.get("wer"), "n_personal": e.get("n")}
    store.write_json(p, rep)
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--root")
    a = ap.parse_args(argv)
    rep = mac_merge(store.root(a.root))
    print(json.dumps({k: rep.get(k) for k in ("date", "status", "dictations", "link", "gold")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
