source ~/tts/bin/activate
pkill -f "port 18198" 2>/dev/null; sleep 1
cd /mnt/c/cluster/voice-live/staged-v4
python vl_tts_server.py --host 127.0.0.1 --port 18198 --device cpu --threads 4 --keepwarm-s 0 --champion /tmp/champ_test.json \
  --weights /mnt/c/models/pocket/english --voice /mnt/c/cluster/voice-live/voice/owner_pocket_long.safetensors > /tmp/stage_tts.log 2>&1 &
PID=$!
for i in $(seq 1 60); do curl -s -m 2 http://127.0.0.1:18198/health >/dev/null && break; sleep 2; done
texts=("Hello everyone, thanks for joining today." "We shipped the new build this morning and it looks stable." "Let me walk you through the plan for next week." "Okay, so the main risk is the schedule." "Thanks, that makes sense to me." "I think we should wait for the numbers first.")
python3 - "$PID" <<'PY'
import json, subprocess, sys, time
texts = ["Hello everyone, thanks for joining today.", "We shipped the new build this morning and it looks stable.", "Let me walk you through the plan for next week.", "Okay, so the main risk is the schedule.", "Thanks, that makes sense to me.", "I think we should wait for the numbers first."]
import http.client
def ttfb(port, text, utt=None):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    h = {"Content-Type": "application/json"}
    if utt: h.update({"X-VL-Utt": utt, "X-VL-Src": "test"})
    t0 = time.perf_counter(); c.request("POST", "/tts", json.dumps({"text": text}), h)
    r = c.getresponse(); r.read(1024); t1 = (time.perf_counter() - t0) * 1e3
    while r.read(65536): pass
    c.close(); return t1, (time.perf_counter() - t0) * 1e3
for p, u in ((18098, None), (18198, "v4tD-0")):      # warm both
    ttfb(p, texts[0], u)
live, new = [], []
for i in range(30):
    t = texts[i % len(texts)]
    live.append(ttfb(18098, t)[0]); new.append(ttfb(18198, t, f"v4tD-{i+1}")[0])
def pc(a, q): a = sorted(a); return round(a[min(len(a)-1, int(q * len(a)))], 1)
print("first-byte ms live  p50/p90", pc(live, .5), pc(live, .9))
print("first-byte ms new   p50/p90", pc(new, .5), pc(new, .9))
PY
echo '{"id":"test-champ","voice":"C:\\cluster\\voice-live\\voice\\owner_pocket_long.safetensors"}' > /tmp/champ_test.json
curl -s -X POST http://127.0.0.1:18198/reload_voice; echo
curl -s http://127.0.0.1:18198/health | python3 -c "import sys,json;print('voice',json.load(sys.stdin)['voice'])"
echo '{"id":"bad","voice":"C:\\nope\\x.safetensors"}' > /tmp/champ_test.json
curl -s -X POST http://127.0.0.1:18198/reload_voice | cut -c1-120; echo
curl -s -m 20 -X POST -H 'Content-Type: application/json' -d '{"text":"After a bad reload."}' -o /dev/null -w "tts after bad reload http %{http_code}\n" http://127.0.0.1:18198/tts
sleep 2
curl -s http://127.0.0.1:18791/health | python3 -c "import sys,json;print('collector counts',json.load(sys.stdin)['counts'])"
kill $PID; rm -f /tmp/champ_test.json
