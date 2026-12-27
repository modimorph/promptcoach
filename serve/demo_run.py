#!/usr/bin/env python3
import json, sys, time, http.client, urllib.parse
URL = sys.argv[1]; OUT = sys.argv[2]
SYS = "Rewrite the user's text as a clearer, tighter prompt. Keep the meaning. Keep the language. Output only the rewrite."
TYPED = ["[redacted demo prompt 1]", "[redacted demo prompt 2]", "[redacted demo prompt 3]", "[redacted demo prompt 4]", "[redacted demo prompt 5]", "[redacted demo prompt 6]"]
REAL = ["[redacted real prompt 1]", "[redacted real prompt 2]", "[redacted real prompt 3]", "[redacted real prompt 4]", "[redacted real prompt 5]", "[redacted real prompt 6]"]
u = urllib.parse.urlsplit(URL)
def call(text):
    b = {"model":"coach","temperature":0.2,"max_tokens":256,"stream":True,"stream_options":{"include_usage":True},
         "chat_template_kwargs":{"enable_thinking":False},
         "messages":[{"role":"system","content":SYS},{"role":"user","content":text}]}
    c = http.client.HTTPConnection(u.hostname,u.port,timeout=60); t0=time.perf_counter()
    c.request("POST","/v1/chat/completions",json.dumps(b),{"Content-Type":"application/json"}); r=c.getresponse()
    ttft=None; out=[]; tm={}
    for line in r:
        line=line.strip()
        if not line.startswith(b"data:") or line[5:].strip()==b"[DONE]": continue
        j=json.loads(line[5:]); tm=j.get("timings") or tm
        for ch in j.get("choices") or []:
            d=(ch.get("delta") or {}).get("content")
            if d: ttft=ttft or time.perf_counter(); out.append(d)
    tot=(time.perf_counter()-t0)*1e3
    return dict(out="".join(out).strip(), total_ms=round(tot), ttft_ms=round(((ttft or t0)-t0)*1e3), tok_s=round(tm.get("predicted_per_second") or 0), tokens=tm.get("predicted_n"),
                draft_n=tm.get("draft_n"), draft_acc=tm.get("draft_n_accepted"))
call("pls fix this text for me, it have some mistake")
rows=[]
for kind,items in (("typed",TYPED),("real",REAL)):
    for t in items:
        r=call(t); r.update(kind=kind,input=t); rows.append(r)
json.dump(rows,open(OUT,"w"),ensure_ascii=False,indent=1)
print(len(rows),"rows")
