#!/usr/bin/env python3
import json, re, sys, difflib
norm = lambda w: re.sub(r"[^a-z0-9']", "", w.lower())
def load(p):
    L = [json.loads(l) for l in open(p)]; return L[0]["t0"], [d for d in L[1:] if "text" in d]
def toks(s): return [norm(x) for x in s.split() if norm(x)]
t0, R = load(sys.argv[1])
tt0, T = load(sys.argv[2])
truth = []
for d in T:
    if d["final"]:
        for w, s, e in d["words"]:
            for x in w.split():
                if norm(x): truth.append((norm(x), e))
committed, ctime = [], []
seg_base = 0
prev = None
for d in R:
    h = toks(d["text"])
    if d["final"]:
        new = h[len(committed) - seg_base:]
        committed += new; ctime += [d["t"] - t0] * len(new)
        seg_base = len(committed); prev = None; continue
    if prev is not None:
        k = 0
        while k < min(len(h), len(prev)) and h[k] == prev[k]: k += 1
        if k > len(committed) - seg_base:
            new = h[len(committed) - seg_base:k]
            committed += new; ctime += [d["t"] - t0] * len(new)
    prev = h
sm = difflib.SequenceMatcher(None, [w for w, _ in truth], committed, autojunk=False)
lags = []
for a, b, n in sm.get_matching_blocks():
    for i in range(n): lags.append((ctime[b + i] - truth[a + i][1]) * 1e3)
ref = toks(open(sys.argv[3]).read()) if len(sys.argv) > 3 else None
q = lambda v, p: sorted(v)[int(p * (len(v) - 1))]
print(f"committed {len(committed)} matched {len(lags)}/{len(truth)} | commit lag p50 {q(lags,.5):.0f} p90 {q(lags,.9):.0f} max {max(lags):.0f} ms")
if ref:
    import itertools
    sm2 = difflib.SequenceMatcher(None, ref, committed, autojunk=False)
    ed = sum(max(i2 - i1, j2 - j1) for tag, i1, i2, j1, j2 in sm2.get_opcodes() if tag != "equal")
    print(f"WER vs fluent reference {ed / len(ref):.3f}  ({ed}/{len(ref)})")
