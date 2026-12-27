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
[ "$PORT" = 8085 ] || export COACH_URL="${COACH_URL:-http://${COACH_HOST:?server not configured: set COACH_HOST or COACH_URL}:$PORT/v1}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BIN="${COACH_BIN:-$ROOT/app/.build/release/PromptCoach}"
[ -x "$BIN" ] && "$BIN" --request-body x 2>/dev/null | grep -q '"_prompt_version"' || { echo "no request builder in $BIN; run app/build_app.sh --no-install first" >&2; exit 3; }
ARGS=(--request-body "$1" --size "${COACH_SIZE:-medium}")
[ -n "$COACH_PROMPT" ] && ARGS+=(--prompt "$COACH_PROMPT")
[ -n "$COACH_CONTEXT_FILE" ] && ARGS+=(--context-file "$COACH_CONTEXT_FILE")
BODY="$("$BIN" "${ARGS[@]}")" || { echo "request builder failed: $BIN" >&2; exit 3; }
TEXT="$1" BODY="$BODY" BIN="$BIN" exec python3 - <<'PY'
import json, os, time, http.client, urllib.parse
body = json.loads(os.environ["BODY"])
pv = body.pop("_prompt_version", "?"); app_url = body.pop("_url", "")
url = os.environ.get("COACH_URL") or app_url
if not url:
    raise SystemExit("server not configured: set serverURL in ~/.config/prompt-coach/config.json (see app/config.example.json)")
size = os.environ.get("COACH_SIZE") or "medium"
n = max(1, len(os.environ["TEXT"].split()))
src = f"app request builder {os.environ['BIN']} + prompt {pv} + size {size}"
u = urllib.parse.urlsplit(url.rstrip("/") + "/chat/completions")
body["stream_options"] = {"include_usage": True}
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
