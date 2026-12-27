#!/usr/bin/env python3
import argparse, collections, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def is_fragment(text):
    t = text.rstrip()
    return len(t) < 120 and not re.search(r"[.?!:)\]`]$", t)


def classify(r):
    d, trig = r["decision"], r.get("trigger") or ""
    reason = trig.split(":", 1)[1] if ":" in trig else ""
    if d == "approve": return "ok: approved"
    if d == "deny": return "ok: denied (user's choice)"
    if d == "noop":
        if r.get("latency_ms", 0) == 0: return "no change: only locked text"
        return "WRONG TEXT READ: fragment -> no change" if is_fragment(r["original"]) else "no change: model returned the same text"
    if d == "stale":
        return "NO REPLY before submit" if not r.get("rewrite") else "ok: submitted without approving"
    if d == "error":
        if reason == "offline": return "NO REPLY: server offline"
        if reason == "focus_moved": return "WRONG TARGET: focus moved at Approve"
        if reason in ("verify_failed", "text_changed"): return "PASTE FAILURE: " + reason
        return "ERROR: other (%s)" % (reason or "request failed")
    return "other: " + d


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default="2026-11-20")
    ap.add_argument("--until", default="9999")
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(os.path.join(ROOT, "data/events.jsonl"))]
    seen, c = set(), collections.Counter()
    for r in rows:
        if not (a.since <= r["ts"][:10] < a.until): continue
        if r["id"] in seen: continue
        seen.add(r["id"])
        c[classify(r)] += 1
    n = sum(c.values())
    print(f"events {a.since}..{a.until}: {n} box decisions")
    for k, v in sorted(c.items(), key=lambda kv: (-kv[1], kv[0])): print(f"  {v:4d}  {k}")

    shown = ready = 0
    for l in open(os.path.join(ROOT, "logs/spec-metrics.jsonl")):
        m = json.loads(l)
        if not (a.since <= m["ts"][:10] < a.until): continue
        shown += m["event"] == "box_shown"; ready += m["event"] == "box_ready"
    print(f"spec boxes: shown {shown}, got a rewrite {ready}, never ready {shown - ready}")

    sel = collections.Counter()
    for l in open(os.path.join(ROOT, "logs/app-debug.log"), errors="replace"):
        if not (a.since <= l[:10] < a.until): continue
        if "NOTE term select" in l or "NOTE ax select" in l or "guard reject term select" in l:
            s = re.sub(r"len=\d+", "", l[21:]).strip()
            s = re.sub(r" (com\.[\w.]+) spans=.*", r" \1", s)
            sel[s] += 1
    print("selection notes (debug log):")
    for k, v in sel.most_common(): print(f"  {v:4d}  {k}")


if __name__ == "__main__":
    main()
