#!/usr/bin/env python3
import json, sys, time, re, pathlib, http.client, urllib.parse, statistics as st
H = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(H / "live"))
import ast
_t=ast.parse(open(H/'live/stream.py').read())
STREAM_PROMPT=next(ast.literal_eval(n.value) for n in _t.body if isinstance(n,ast.Assign) and getattr(n.targets[0],'id','')=='STREAM_PROMPT')
import guard
URL, MODEL = sys.argv[1], sys.argv[2]
K = int(sys.argv[3]) if len(sys.argv) > 3 else 7
TAG = sys.argv[4] if len(sys.argv) > 4 else MODEL.split("/")[-1]
EX = "okay so the plan is we compared three tools, the oldest was too slow, the newer one looked fine but cost a lot, so in the end we picked the open tool"
mono = open(H / "stream/test/mono60.txt").read()
sents = [re.sub(r"\[\[slnc \d+\]\]", "", s).strip() for s in re.split(r"\[\[slnc \d+\]\]", mono)]
scripts = [EX] + [s for s in sents if s]
u = urllib.parse.urlsplit(URL)
def conn(): return http.client.HTTPConnection(u.hostname, u.port, timeout=8)
c = conn()
def call(user):
    body = {"model": MODEL, "temperature": 0.1, "max_tokens": 40, "stream": True,
            "chat_template_kwargs": {"enable_thinking": False},
            "messages": [{"role": "system", "content": STREAM_PROMPT}, {"role": "user", "content": user}]}
    global c
    t0 = time.perf_counter(); ttft = None; txt = ""; n = 0
    try:
        c.request("POST", u.path.rstrip("/") + "/chat/completions", json.dumps(body), {"Content-Type": "application/json"})
        r = c.getresponse()
        for line in r:
            line = line.strip()
            if not line.startswith(b"data:") or line.endswith(b"[DONE]"): continue
            d = json.loads(line[5:])["choices"][0].get("delta", {}).get("content")
            if d:
                if ttft is None: ttft = time.perf_counter() - t0
                txt += d; n += 1
    except Exception as e:
        c = conn(); return None, None, None, 0
    tot = time.perf_counter() - t0
    return txt.strip().split("\n")[0], ttft, tot, n
call("Source so far: (start)\nYour interpretation so far: (start)\nNEW source words: hello there")
rows = []; report = []
for s in scripts:
    w = s.split(); chunks = [" ".join(w[i:i + K]) for i in range(0, len(w), K)]
    src, out = [], []
    for ch in chunks:
        user = f"Source so far: {' '.join(src) or '(start)'}\nYour interpretation so far: {' '.join(out) or '(start)'}\nNEW source words: {ch}"
        o, ttft, tot, n = call(user)
        src.append(ch); out.append(o or ch)
        if o: rows.append((ttft * 1e3, tot * 1e3, n / max(tot - ttft, 1e-3) if n > 1 else None))
    full = " ".join(out); raw = guard.clean_raw(s) if hasattr(guard, "clean_raw") else s
    ratio = len(full.split()) / len(raw.split())
    ok = guard.numbers(raw) == guard.numbers(full) and guard.negated(raw) == guard.negated(full)
    report.append((ratio, ok)); print(f"[{ratio:.2f} guard-ok={ok}] {s}\n   => {full}", flush=True)
tt = [r[0] for r in rows]; to = [r[1] for r in rows]; tp = [r[2] for r in rows if r[2]]
print(f"\n{TAG} K={K}: chunks={len(rows)} TTFT p50 {st.median(tt):.0f} p95 {sorted(tt)[int(.95*len(tt))-1]:.0f} ms | total p50 {st.median(to):.0f} p95 {sorted(to)[int(.95*len(to))-1]:.0f} ms | tok/s p50 {st.median(tp):.0f}")
print(f"length ratio mean {st.mean(r[0] for r in report):.2f} max {max(r[0] for r in report):.2f}; numbers+negation kept {sum(r[1] for r in report)}/{len(report)}")
