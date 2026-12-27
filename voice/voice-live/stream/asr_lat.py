#!/usr/bin/env python3
import json, re, sys, statistics as S
L = [json.loads(l) for l in open(sys.argv[1])]
t0 = L[0]["t0"]; R = [d for d in L[1:] if "words" in d]
norm = lambda w: re.sub(r"[^a-z0-9']", "", w.lower())
def toks(d):
    out = []
    for w, s, e in d["words"]:
        for x in w.split():
            if norm(x): out.append((norm(x), s, e))
    return out
truth = [w for d in R if d["final"] for w in toks(d)]
seen, stable = [], []
for (w, s, e) in truth:
    first = None; last_absent = None
    for d in R:
        hit = any(x == w and abs(xs - s) < 0.25 for x, xs, xe in toks(d))
        cover = d["a0"] <= s + 0.01 and d["a1"] >= e - 0.01 if not d["final"] else True
        if hit and first is None: first = d["t"]
        if not hit and d["a0"] <= s <= d["a1"]: last_absent = d["t"]
    tw = t0 + e
    if first: seen.append((first - tw) * 1e3)
    st = None
    for d in R:
        if (last_absent is None or d["t"] > last_absent) and any(x == w and abs(xs - s) < 0.25 for x, xs, xe in toks(d)):
            st = d["t"]; break
    if st: stable.append((st - tw) * 1e3)
q = lambda v, p: sorted(v)[int(p * (len(v) - 1))] if v else None
print(f"words {len(truth)} first_seen p50 {q(seen,.5):.0f} p90 {q(seen,.9):.0f} ms | stable p50 {q(stable,.5):.0f} p90 {q(stable,.9):.0f} ms | results {len(R)}")
