import json, sys, time, urllib.request, datetime as dt
dur = float(sys.argv[1]); url = "http://127.0.0.1:8085/v1/chat/completions"
body = json.dumps({"model": "coach", "max_tokens": 16, "temperature": 0.2, "stream": False, "chat_template_kwargs": {"enable_thinking": False},
  "messages": [{"role": "system", "content": "Rewrite the user's text as a clearer, tighter prompt. Keep the meaning. Keep the language. Output only the rewrite."},
               {"role": "user", "content": "pls fix the bug in my login page its broken"}]}).encode()
t_end = time.time() + dur; ok = bad = 0; first_bad = last_bad = None; prev = None
while time.time() < t_end:
    t0 = time.time()
    try:
        r = urllib.request.urlopen(urllib.request.Request(url, body, {"Content-Type": "application/json"}), timeout=20)
        j = json.loads(r.read()); st = "ok"; ok += 1; tm = j.get("timings", {})
        info = f"prompt_n={tm.get('prompt_n')} cache_n={tm.get('cache_n')} prompt_ms={tm.get('prompt_ms', 0):.0f}"
    except Exception as e:
        st = "FAIL"; bad += 1; info = repr(e)[:90]; last_bad = time.time(); first_bad = first_bad or time.time()
    if st != prev or "prompt_n=53" in info or (st == "ok" and prev == "FAIL"):
        print(f"{dt.datetime.now():%H:%M:%S.%f}"[:-3], st, f"{(time.time()-t0)*1e3:.0f}ms", info, flush=True)
    prev = st
    time.sleep(max(0, 0.5 - (time.time() - t0)))
print(f"SUMMARY ok={ok} failed={bad} outage_s={(last_bad - first_bad) if first_bad else 0:.1f}", flush=True)
