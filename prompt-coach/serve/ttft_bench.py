#!/usr/bin/env python3
import http.client, json, statistics, sys, time, urllib.parse
args = sys.argv[1:]
n = int(args[args.index("--n") + 1]) if "--n" in args else 5
text = args[args.index("--text") + 1] if "--text" in args else "pls fix the bug in my login page its broken"
urls = [a for a in args if a.startswith("http")]
GAP = float(args[args.index("--gap") + 1]) if "--gap" in args else 0.0
KA = "--keepalive" in args
conns = {}
SYS = "Rewrite the user's text as a clearer, tighter prompt. Keep the meaning. Keep the language. Output only the rewrite."
body = json.dumps({"model": "coach", "temperature": 0.2, "max_tokens": 256, "stream": True, "stream_options": {"include_usage": True},
                   "chat_template_kwargs": {"enable_thinking": False},
                   "messages": [{"role": "system", "content": SYS}, {"role": "user", "content": text}]})
def one(url):
    u = urllib.parse.urlsplit(url)
    t0 = time.perf_counter()
    c = conns.get(url) if KA else None
    c = c or http.client.HTTPConnection(u.hostname, u.port, timeout=60)
    c.request("POST", "/v1/chat/completions", body, {"Content-Type": "application/json"})
    r = c.getresponse(); th = time.perf_counter()
    ttft = None; tm = {}; ntok = 0
    for line in r:
        line = line.strip()
        if not line.startswith(b"data:") or line[5:].strip() == b"[DONE]":
            continue
        j = json.loads(line[5:]); tm = j.get("timings") or tm
        for ch in j.get("choices") or []:
            if (ch.get("delta") or {}).get("content"):
                ttft = ttft or time.perf_counter(); ntok += 1
    tot = time.perf_counter() - t0
    if KA and not r.will_close:
        conns[url] = c
    else:
        c.close(); conns.pop(url, None)
    return dict(ttft=((ttft or t0) - t0) * 1e3, hdr=(th - t0) * 1e3, total=tot * 1e3, prompt_ms=tm.get("prompt_ms", -1),
                prompt_n=tm.get("prompt_n", -1), cache_n=tm.get("cache_n", -1), pred_ms=tm.get("predicted_ms", -1),
                pred_n=tm.get("predicted_n", -1), tps=tm.get("predicted_per_second", 0), draft_n=tm.get("draft_n", 0),
                draft_acc=tm.get("draft_n_accepted", 0))
for url in urls:
    one(url)
    rows = []
    for _ in range(n):
        time.sleep(GAP); rows.append(one(url))
    for i, r in enumerate(rows, 1):
        print(f"{url} run{i} ttft={r['ttft']:.0f} hdr={r['hdr']:.0f} total={r['total']:.0f} prompt_ms={r['prompt_ms']:.0f} "
              f"prompt_n={r['prompt_n']} cache_n={r['cache_n']} pred_ms={r['pred_ms']:.0f} pred_n={r['pred_n']} tps={r['tps']:.0f} "
              f"draft={r['draft_acc']}/{r['draft_n']}", flush=True)
    med = lambda k: statistics.median(r[k] for r in rows)
    print(f"SUMMARY {url} keepalive={KA} n={n} median_ttft={med('ttft'):.0f} median_total={med('total'):.0f} median_prompt_ms={med('prompt_ms'):.0f} "
          f"median_pred_ms={med('pred_ms'):.0f} median_tps={med('tps'):.0f}", flush=True)
