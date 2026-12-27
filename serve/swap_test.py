#!/usr/bin/env python3
import json, subprocess, sys, threading, time, urllib.request, os, datetime as dt

URL = (sys.argv[sys.argv.index("--url") + 1] if "--url" in sys.argv else "http://100.100.0.10:8085") + "/v1/chat/completions"
LOG = sys.argv[sys.argv.index("--log") + 1] if "--log" in sys.argv else os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "swap-test.log")
BASE = r"C:\models\prompt-coach\qwen3.5-4b\gguf\Qwen3.5-4B-Q4_K_M.gguf"
ZERO = r"C:\cluster\prompt-coach\serve\lora\qwen35-a.gguf"
BODY = json.dumps({"model": "coach", "max_tokens": 24, "temperature": 0.2, "stream": False, "chat_template_kwargs": {"enable_thinking": False},
                   "messages": [{"role": "system", "content": "Rewrite the user text as a clearer prompt. Output only the rewrite."},
                                {"role": "user", "content": "pls fix the bug in my login page its broken"}]}).encode()
stop, sent, bad = False, [0], []


def log(m):
    line = f"{dt.datetime.now():%F %T} {m}"
    print(line, flush=True)
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    open(LOG, "a").write(line + "\n")


def loop():
    while not stop:
        t0 = time.time()
        sent[0] += 1
        try:
            req = urllib.request.Request(URL, data=BODY, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                txt = (json.loads(r.read())["choices"][0]["message"]["content"] or "").strip()
            if r.status != 200 or not txt:
                bad.append((sent[0], f"status {r.status} empty={not txt}"))
        except Exception as e:          # noqa: BLE001
            bad.append((sent[0], repr(e)[:120]))
        time.sleep(max(0, 0.25 - (time.time() - t0)))


def swap(model, flags):
    cmd = ["ssh", "pc", f"powershell -NoProfile -ExecutionPolicy Bypass -File C:\\cluster\\prompt-coach\\serve\\coach-bluegreen.ps1 -Model '{model}'"
           + (f" -Flags '{flags}'" if flags else "")]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    log(f"swap model={model.split(chr(92))[-1]} flags='{flags}' rc={r.returncode} {r.stdout.strip()[-120:]} {r.stderr.strip()[-200:] if r.returncode else ''}")
    return r.returncode


t = threading.Thread(target=loop); t.start()
time.sleep(5)
rc1 = swap(BASE, f"--lora {ZERO}")
time.sleep(5)
rc2 = swap(BASE, "")
time.sleep(5)
stop = True; t.join()
log(f"requests={sent[0]} failed={len(bad)} swaps_rc={rc1},{rc2}")
for n, e in bad[:10]:
    log(f"  fail #{n}: {e}")
sys.exit(0 if not bad and rc1 == 0 and rc2 == 0 else 1)
