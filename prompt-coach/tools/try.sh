#!/bin/bash
set -e
PORT=8085
while [ $# -gt 1 ]; do case "$1" in
  --model) case "$2" in 4b) PORT=8085;; 27b) PORT=8084;; 06b|0.6b) PORT=8083;; *) echo "unknown model $2" >&2; exit 2;; esac; shift 2;;
  --port) PORT="$2"; shift 2;;
  --prompt) export COACH_PROMPT="$2"; shift 2;;
  --size) case "$2" in short|medium|long) export COACH_SIZE="$2";; *) echo "unknown size $2" >&2; exit 2;; esac; shift 2;;
  --context) [ -f "$2" ] || { echo "no context file $2" >&2; exit 2; }; export COACH_CONTEXT_FILE="$2"; shift 2;; *) break;; esac; done
[ -n "$1" ] || { echo 'usage: try.sh [--model 4b|27b|06b | --port N] "text"' >&2; exit 2; }
export COACH_URL="${COACH_URL:-http://100.100.0.10:$PORT/v1}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TEXT="$1" ROOT="$ROOT" exec python3 - <<'PY'
import json, os, time, http.client, urllib.parse, glob
root = os.environ["ROOT"]
cfg = {"serverURL": "http://100.100.0.10:8083/v1", "model": "coach",
       "systemPrompt": None,
       "temperature": 0.2, "maxTokens": 256}
for p in glob.glob(os.path.expanduser("~/Library/Application Support/PromptCoach/config.json")) + \
         [os.path.expanduser("~/.config/promptcoach/config.json"), root + "/app/config.example.json"]:
    if os.path.exists(p):
        cfg.update(json.load(open(p))); src = p; break
else:
    src = "app defaults"
if not cfg.get("systemPrompt"):     # the ONE shared prompt store (same files the app, teacher and eval read)
    pd = os.path.join(root, "lab", "prompts")
    ver = os.environ.get("COACH_PROMPT") or "v9"
    cfg["systemPrompt"] = open(f"{pd}/rewrite_{ver}.txt").read().strip()
    src += f" + prompt {ver}"
# Size and context, the same order as the app: base, context block, length line last (28 Nov 2026).
pd = os.path.join(root, "lab", "prompts")
size = os.environ.get("COACH_SIZE") or "medium"
st = json.load(open(pd + "/size.json"))
ctx = open(os.environ["COACH_CONTEXT_FILE"]).read().strip() if os.environ.get("COACH_CONTEXT_FILE") else ""
if ctx:
    mx = int(st.get("contextMaxChars", 1500))
    if len(ctx) > mx:
        tail = ctx[-mx:]; nl = tail.find("\n")
        ctx = tail[nl + 1:] if 0 <= nl < mx // 3 else tail
    ctx = ctx.replace("<<<", "<<").replace(">>>", ">>")
    cfg["systemPrompt"] += "\n\n" + open(pd + "/context.txt").read().strip().replace("{context}", ctx)
n = max(1, len(os.environ["TEXT"].split())); b = st[size]
r = lambda x: int(x + 0.5)        # Swift .rounded() (half away from zero), not Python's banker's round
lo = max(1, r(n * b["min"])); hi = max(lo + 1, r(n * b["max"])); tg = min(max(r(n * b["target"]), lo), hi)
cfg["systemPrompt"] += "\n\n" + open(f"{pd}/size_{size}.txt").read().strip().replace("{words}", str(n)).replace("{min}", str(lo)).replace("{max}", str(hi)).replace("{target}", str(tg))
src += f" + size {size}" + (f" + context {len(ctx)} chars" if ctx else "")
url = os.environ.get("COACH_URL") or cfg["serverURL"]
u = urllib.parse.urlsplit(url.rstrip("/") + "/chat/completions")
body = {"model": cfg["model"], "temperature": cfg["temperature"], "max_tokens": cfg["maxTokens"], "stream": True,
        "stream_options": {"include_usage": True}, "chat_template_kwargs": {"enable_thinking": False},
        "messages": [{"role": "system", "content": cfg["systemPrompt"]}, {"role": "user", "content": os.environ["TEXT"]}]}
c = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=30)
t0 = time.perf_counter()
c.request("POST", u.path, json.dumps(body), {"Content-Type": "application/json"})
r = c.getresponse()
if r.status != 200:
    raise SystemExit(f"HTTP {r.status}: {r.read()[:300]!r}")
ttft = None; out = []; tm = {}
for line in r:
    line = line.strip()
    if not line.startswith(b"data:") or line[5:].strip() == b"[DONE]":
        continue
    j = json.loads(line[5:])
    tm = j.get("timings") or tm
    for ch in j.get("choices") or []:
        d = (ch.get("delta") or {}).get("content")
        if d:
            ttft = ttft or time.perf_counter(); out.append(d)
tot = (time.perf_counter() - t0) * 1e3
print("".join(out).strip())
out_text = "".join(out).strip()
print(f"-- words {len(out_text.split())}/{n} = {len(out_text.split())/n:.2f}x | size {size}")
print(f"-- {tot:.0f} ms round trip | TTFT {((ttft or t0)-t0)*1e3:.0f} ms | {tm.get('predicted_per_second', 0):.0f} tok/s | {tm.get('predicted_n','?')} tokens | {url} | config: {src}")
PY
