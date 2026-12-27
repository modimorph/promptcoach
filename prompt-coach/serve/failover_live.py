#!/usr/bin/env python3
import http.client, json, subprocess, sys, threading, time, urllib.parse
a = sys.argv[1:]
arg = lambda k, d: type(d)(a[a.index(k) + 1]) if k in a else d
TOK, SECS, KILL = arg("--tokens", 24), arg("--secs", 20.0), arg("--kill-at", 6.0)
S = r"C:\cluster\prompt-coach\serve"
up = json.load(open(S + r"\arms.json", encoding="utf-8-sig"))["upstream"]
port = urllib.parse.urlsplit(up).port
BODY = json.dumps({"model": "coach", "max_tokens": TOK, "temperature": 0.2, "stream": False, "chat_template_kwargs": {"enable_thinking": False},
                   "messages": [{"role": "system", "content": "Rewrite the user's text as a clearer, tighter prompt. Keep the meaning. Keep the language. Output only the rewrite."},
                               {"role": "user", "content": "pls fix the bug in my login page its broken and also explain why it happens in detail"}]})
t0 = time.time(); rows = []; killed = [None]


def kill():
    time.sleep(KILL)
    killed[0] = time.time() - t0
    subprocess.run(["powershell", "-NoProfile", "-Command", f"Get-NetTCPConnection -LocalPort {port} -State Listen | ForEach-Object {{ Stop-Process -Id $_.OwningProcess -Force }}"],
                   capture_output=True)


threading.Thread(target=kill, daemon=True).start()
while time.time() - t0 < SECS:
    s = time.time(); ok, fo, err = False, False, ""
    try:
        c = http.client.HTTPConnection("127.0.0.1", 8085, timeout=30)
        c.request("POST", "/v1/chat/completions", BODY, {"Content-Type": "application/json"})
        r = c.getresponse(); d = r.read(); fo = r.getheader("X-Coach-Failover") == "true"
        ok = r.status == 200 and bool(json.loads(d)["choices"][0]["message"]["content"].strip())
        err = "" if ok else f"status {r.status}"
        c.close()
    except Exception as e:  # noqa: BLE001
        err = repr(e)[:80]
    rows.append((s - t0, time.time() - s, ok, fo, err))
    time.sleep(0.1)
oks = [r for r in rows if r[2]]
gaps = [(oks[i + 1][0] + oks[i + 1][1]) - (oks[i][0] + oks[i][1]) for i in range(len(oks) - 1)]
print(f"killed active :{port} at t={killed[0]:.2f}s tokens={TOK}")
print(f"requests={len(rows)} failed={len(rows) - len(oks)} served_by_standby={sum(r[3] for r in rows)}")
print(f"max_latency_ms={max(r[1] for r in rows) * 1e3:.0f} max_gap_ms={max(gaps) * 1e3:.0f} median_latency_ms={sorted(r[1] for r in rows)[len(rows) // 2] * 1e3:.0f}")
for r in rows:
    if not r[2] or r[3] or r[1] > 0.6:
        print(f"  t={r[0]:.2f} lat={r[1] * 1e3:.0f}ms ok={r[2]} failover={r[3]} {r[4]}")
