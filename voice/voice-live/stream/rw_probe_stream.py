#!/usr/bin/env python3
import json, sys, time, pathlib, http.client
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "live"))
from stream import STREAM_PROMPT
K = int(sys.argv[1]) if len(sys.argv) > 1 else 3
EX = "okay so the plan is we compared three tools, the oldest was too slow, the newer one looked fine but cost a lot, so in the end we picked the open tool"
w = EX.split()
chunks = [" ".join(w[i:i + K]) for i in range(0, len(w), K)]
c = http.client.HTTPConnection("100.100.0.10", 8085, timeout=5)
src, out, rows = [], [], []
for ch in chunks:
    user = f"Source so far: {' '.join(src) or '(start)'}\nYour interpretation so far: {' '.join(out) or '(start)'}\nNEW source words: {ch}"
    body = {"model": "coach", "temperature": 0.1, "max_tokens": int(len(ch.split()) * 2.4) + 10, "stream": False,
            "chat_template_kwargs": {"enable_thinking": False},
            "messages": [{"role": "system", "content": STREAM_PROMPT}, {"role": "user", "content": user}]}
    t = time.perf_counter()
    try:
        c.request("POST", "/v1/chat/completions", json.dumps(body), {"Content-Type": "application/json"})
        j = json.loads(c.getresponse().read())
        o = j["choices"][0]["message"]["content"].strip().split("\n")[0]
        tm = j.get("timings") or {}
        srv = round(tm.get("prompt_ms", 0) + tm.get("predicted_ms", 0))
    except Exception as e:
        o, srv = None, None
        c = http.client.HTTPConnection("100.100.0.10", 8085, timeout=5)
    ms = round((time.perf_counter() - t) * 1e3)
    src.append(ch); out.append(o or ch)
    rows.append({"src": ch, "out": o, "wall_ms": ms, "server_ms": srv})
    print(f"{ms:5d} ms (server {srv}) | {ch} => {o}", flush=True)
nin, nout = len(EX.split()), len(" ".join(out).split())
print("FULL OUTPUT:", " ".join(out))
print(f"length ratio {nout / nin:.2f}")
json.dump(rows, open(pathlib.Path(__file__).parent / f"test/rw_example_k{K}.json", "w"), indent=1)
