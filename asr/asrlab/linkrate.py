import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

from . import store

HS_LINE = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d): stt: code=(-?\d+) ([\d.]+)s chars=(-?\d+)")
MATCH_S = 8.0


def parse_hs(text: str) -> list[dict]:
    out = []
    for line in text.splitlines():
        m = HS_LINE.match(line.strip())
        if m:
            out.append({"ts": m.group(1), "code": int(m.group(2)), "secs": float(m.group(3)), "chars": int(m.group(4))})
    return out


def read_hs_console(timeout: int = 8) -> str:
    try:
        r = subprocess.run(["hs", "-c", "return hs.console.getConsole()"], capture_output=True, text=True, timeout=timeout)
        return r.stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def persist_hs(r: Path, lines: list[dict]) -> list[dict]:
    p = r / "data/asr/hs-stt-lines.jsonl"
    have = {x["ts"] for x in store.read_jsonl(p)}
    for x in lines:
        if x["ts"] not in have:
            store.append_jsonl(p, x); have.add(x["ts"])
    return store.read_jsonl(p)


def _t(s: str) -> dt.datetime:
    s = s.replace("Z", "+00:00")
    t = dt.datetime.fromisoformat(s if "T" in s else s.replace(" ", "T"))
    return t.astimezone() if t.tzinfo else t.astimezone()


def compute(r: Path, hs_lines: list[dict], since: dt.datetime | None = None, now: dt.datetime | None = None) -> dict:
    now = now or dt.datetime.now().astimezone()
    log = store.stt_log(r)
    first_stage = min((_t(x["ts"]) for x in log if x.get("kind") == "stage"), default=None)
    since = since or (first_stage - dt.timedelta(seconds=MATCH_S) if first_stage else None)
    dict_lines = [h for h in hs_lines if h["code"] == 0 and h["chars"] > 0 and (since is None or _t(h["ts"]) >= since)]
    stages = [x for x in log if x.get("kind") == "stage" and (since is None or _t(x["ts"]) >= since)]
    claimed = {u: x for x in log if x.get("kind") == "claim" for u in x.get("utts", [])}
    orphan = {x["utt"]: x for x in log if x.get("kind") == "orphan"}
    evs = {e.get("id"): e for e in store.events(r)}

    used, rows = set(), []
    for h in dict_lines:
        th = _t(h["ts"])
        best = None
        for s in stages:
            if s["utt"] in used:
                continue
            gap = (_t(s["ts"]) - th).total_seconds()
            if -2.0 <= gap <= MATCH_S and (best is None or abs(gap) < abs(best[0])):
                best = (gap, s)
        row = {"ts": h["ts"], "staged": best is not None}
        if best:
            u = best[1]["utt"]; used.add(u)
            c = claimed.get(u)
            row.update(utt=u, claimed=c is not None, orphan=u in orphan)
            if c:
                e = evs.get(c["event"])
                ref = (e or {}).get("stt_audio_ref")
                row.update(event=c["event"], event_found=e is not None,
                           audio_ok=bool(ref) and store.audio_path(r, ref).exists(), raw_ok=bool((e or {}).get("stt_raw")))
            else:
                age = (now - _t(best[1]["ts"])).total_seconds()
                row["pending"] = (u not in orphan) and age < 3600
        rows.append(row)
    n = len(rows)
    linked = sum(1 for x in rows if x.get("claimed") and x.get("event_found") and x.get("audio_ok") and x.get("raw_ok"))
    pending = sum(1 for x in rows if x.get("pending"))
    denom = n - pending
    stt_events = [e for e in evs.values() if e.get("source") == "stt" and (since is None or _t(e["ts"]) >= since)]
    return {
        "since": since.isoformat() if since else None,
        "dictations": n, "minutes": None,
        "staged": sum(1 for x in rows if x["staged"]),
        "linked": linked, "orphan": sum(1 for x in rows if x.get("orphan")), "pending": pending,
        "not_staged": sum(1 for x in rows if not x["staged"]),
        "rate": (linked / denom) if denom else None,
        "stage_lines_unmatched": len(stages) - len(used),
        "stt_events": len(stt_events),
        "stt_events_missing_audio": sum(1 for e in stt_events if not e.get("stt_audio_ref")),
        "target": 0.95,
        "rows": rows,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="B0 link rate: Hammerspoon dictations -> app stage -> event with audio.")
    ap.add_argument("--root")
    ap.add_argument("--since", help="ISO date/time; default = first app stage line")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-console", action="store_true", help="do not read the live Hammerspoon console")
    a = ap.parse_args(argv)
    r = store.root(a.root)
    lines = [] if a.no_console else parse_hs(read_hs_console())
    hs_all = persist_hs(r, lines) if lines else store.read_jsonl(r / "data/asr/hs-stt-lines.jsonl")
    res = compute(r, hs_all, _t(a.since) if a.since else None)
    store.write_json(r / "data/asr/b0-latest.json", {k: v for k, v in res.items() if k != "rows"})
    if a.json:
        print(json.dumps({k: v for k, v in res.items() if k != "rows"}, indent=1))
    else:
        rate = "-" if res["rate"] is None else f"{res['rate']:.1%}"
        print(f"B0 since {res['since']}: dictations {res['dictations']}, linked {res['linked']}, orphan {res['orphan']}, "
              f"not seen by app {res['not_staged']}, pending {res['pending']} -> link rate {rate} (target 95 %)")
        print(f"stt events {res['stt_events']}, of which without audio {res['stt_events_missing_audio']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
