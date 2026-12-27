"""Popup event schema v1 (stdlib only).
Usage: python -m coachlab.schema validate FILE..."""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path

SOURCES = {"typed", "stt"}
LABELED = {"approve", "deny", "edit"}
UNLABELED = {"timeout", "error", "noop", "stale"}
DECISIONS = LABELED | UNLABELED
REQUIRED = {"id": str, "ts": str, "source": str, "app": str, "original": str, "rewrite": str,
            "decision": str, "final_text": str, "latency_ms": int, "model_version": str}
OPTIONAL = {"schema_version": int, "field_role": str, "arm": str, "explore": bool, "latency_breakdown": dict,
            "time_to_action_ms": int, "meaning_score": (int, float), "post_edit": str, "trigger": str, "write_method": str,
            "stt_raw": str, "stt_audio_ref": str, "versions": list, "approved_version": int, "prompt_version": str}
ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")


def parse_ts(s: str) -> dt.datetime:
    t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("ts has no UTC offset")
    return t


def validate(ev: dict) -> list[str]:
    errs = []
    if not isinstance(ev, dict):
        return ["not an object"]
    for k, t in REQUIRED.items():
        if k not in ev:
            errs.append(f"missing {k}")
        elif not isinstance(ev[k], t) or (t is int and isinstance(ev[k], bool)):
            errs.append(f"{k} must be {t.__name__}")
    for k, t in OPTIONAL.items():
        if k in ev and ev[k] is not None and (not isinstance(ev[k], t) or (t is int and isinstance(ev[k], bool))):
            errs.append(f"{k} has wrong type")
    if errs:
        return errs
    if not ID_RE.match(ev["id"]):
        errs.append("id must be 8-64 chars [A-Za-z0-9_-]")
    try:
        parse_ts(ev["ts"])
    except Exception as e:
        errs.append(f"ts invalid: {e}")
    if ev["source"] not in SOURCES:
        errs.append(f"source must be one of {sorted(SOURCES)}")
    if ev["decision"] not in DECISIONS:
        errs.append(f"decision must be one of {sorted(DECISIONS)}")
    if not (1 <= len(ev["original"]) <= 8000):
        errs.append("original length must be 1-8000")
    if len(ev["rewrite"]) > 16000:
        errs.append("rewrite too long")
    if ev["latency_ms"] < 0:
        errs.append("latency_ms < 0")
    d = ev["decision"]
    if d == "approve" and ev["final_text"] != ev["rewrite"] and not ev.get("post_edit"):
        errs.append("approve needs final_text == rewrite")
    if (d == "deny" or d in UNLABELED) and ev["final_text"] != ev["original"]:
        errs.append(f"{d} needs final_text == original")
    if d == "edit" and ev["final_text"] == ev["rewrite"]:
        errs.append("edit needs final_text != rewrite")
    return errs


def normalize(ev: dict) -> dict:
    ev = dict(ev)
    pe = ev.get("post_edit")
    if ev.get("decision") == "approve" and pe and pe != ev.get("rewrite"):
        ev["decision"], ev["final_text"] = "edit", pe
    ev.setdefault("schema_version", 1)
    return ev


def read_events(paths) -> tuple[list[dict], list[tuple[str, int, list[str]]]]:
    by_id, rejects = {}, []
    for p in paths:
        for i, line in enumerate(Path(p).read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            if not line.strip():
                continue
            try:
                ev = json.loads(line)
            except Exception as e:
                rejects.append((str(p), i, [f"bad json: {e}"]))
                continue
            errs = validate(ev)
            if errs:
                rejects.append((str(p), i, errs))
                continue
            ev = normalize(ev)
            old = by_id.get(ev["id"])
            if old is None or parse_ts(ev["ts"]) >= parse_ts(old["ts"]):
                by_id[ev["id"]] = ev
    return sorted(by_id.values(), key=lambda e: parse_ts(e["ts"])), rejects


def main(argv=None):
    a = argv if argv is not None else sys.argv[1:]
    if not a or a[0] != "validate":
        print(__doc__)
        return 2
    evs, rej = read_events(a[1:])
    for p, i, e in rej:
        print(f"REJECT {p}:{i}: {'; '.join(e)}")
    print(f"valid={len(evs)} rejected={len(rej)}")
    return 1 if rej else 0


if __name__ == "__main__":
    sys.exit(main())
