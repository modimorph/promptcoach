import json, re, sys, difflib
norm = lambda w: re.sub(r"[^a-z0-9']", "", w.lower())
D = {w.strip().lower() for w in open("/usr/share/dict/words")}
def load(p):
    L = [json.loads(l) for l in open(p)]; return L[0]["t0"], [d for d in L[1:] if "text" in d]
t0, R = load(sys.argv[1]); _, T = load(sys.argv[2])
truth = [(norm(x), e) for d in T if d["final"] for w, s, e in d["words"] for x in w.split() if norm(x)]
finals_text = [norm(x) for d in R if d["final"] for x in d["text"].split() if norm(x)]
for pol in ("la2", "hold0d"):
    com, ct = [], []; base = 0; prev = None
    for d in R:
        h = [norm(x) for x in d["text"].split() if norm(x)]
        b = len(com) - base
        if d["final"]:
            new = h[b:]; com += new; ct += [d["t"] - t0] * len(new); base = len(com); prev = None; continue
        k = 0
        if prev is not None:
            while k < min(len(h), len(prev)) and h[k] == prev[k]: k += 1
        if pol == "hold0d":
            k2 = len(h) - 1 if h and not (h[-1] in D or h[-1][0].isdigit()) else len(h)
            k = max(k, k2) if True else k
        if k > b:
            new = h[b:k]; com += new; ct += [d["t"] - t0] * len(new)
        prev = h
    sm = difflib.SequenceMatcher(None, [w for w, _ in truth], com, autojunk=False)
    lags = [(ct[b + i] - truth[a + i][1]) * 1e3 for a, b, n in sm.get_matching_blocks() for i in range(n)]
    rev = difflib.SequenceMatcher(None, finals_text, com, autojunk=False)
    bad = sum(max(i2 - i1, j2 - j1) for t, i1, i2, j1, j2 in rev.get_opcodes() if t != "equal")
    q = lambda v, p: sorted(v)[int(p * (len(v) - 1))]
    print(f"{pol}: commit lag p50 {q(lags,.5):.0f} p90 {q(lags,.9):.0f} ms, committed words differing from final text {bad}/{len(finals_text)}")
