import http.client, http.server, importlib.util, json, sys, threading, time
spec = importlib.util.spec_from_file_location("rwp", r"C:\cluster\voice-live\staged-v4\rw_proxy.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 18197), m.make_handler("127.0.0.1", 18097)); srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
SYS = "Rewrite the phrase in clear plain English. Output only the phrase."
PH = ["so um we shipped the build this morning", "i think uh we should wait for the numbers", "the main risk is the schedule you know", "thanks that makes sense to me", "let me walk you through the plan", "okay and then we review it on friday"]
def call(port, i, utt=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
    body = json.dumps({"model": "voice-rw", "temperature": 0.1, "max_tokens": 24, "stream": False, "chat_template_kwargs": {"enable_thinking": False},
                       "messages": [{"role": "system", "content": SYS}, {"role": "user", "content": "Phrase: " + PH[i % len(PH)]}]})
    h = {"Content-Type": "application/json"}
    if utt: h.update({"X-VL-Utt": utt, "X-VL-Src": "test"})
    t0 = time.perf_counter(); c.request("POST", "/v1/chat/completions", body, h); r = c.getresponse(); r.read(1)
    t1 = (time.perf_counter() - t0) * 1e3; r.read(); c.close(); return t1, (time.perf_counter() - t0) * 1e3, r.status
call(8097, 0); call(18197, 0, "v4tE-0")
a, b = [], []
for i in range(30):
    a.append(call(8097, i)); b.append(call(18197, i, f"v4tE-{i+1}"))
def pc(x, q): x = sorted(x); return round(x[min(len(x) - 1, int(q * len(x)))], 1)
print("status ok:", all(x[2] == 200 for x in a + b))
for name, v in (("live proxy", a), ("new proxy ", b)):
    print(name, "first-byte p50/p90", pc([x[0] for x in v], .5), pc([x[0] for x in v], .9), " total p50/p90", pc([x[1] for x in v], .5), pc([x[1] for x in v], .9))
time.sleep(2); print("capture sent", m.CAP.sent, "dropped", m.CAP.dropped)
