#!/bin/bash
set -u
BASE=$1; ADAPTER=$2
SV=/mnt/c/cluster/prompt-coach/serve
OUT=/mnt/c/cluster/prompt-coach/ops/state
PY=""
for v in "$HOME/plan40-sglang/.venv" "$HOME/plan40-sglang/venv" "$HOME/plan40-sglang/env"; do
  [ -x "$v/bin/python" ] && PY="$v/bin/python" && break; done
[ -n "$PY" ] || { echo "SGLANG_FAIL no SGLang venv under ~/plan40-sglang"; exit 3; }
PORT=30084; LOG=$OUT/sglang-lora.log
R=$(python3 -c "import json,sys; print(json.load(open(sys.argv[1]))['r'])" "$ADAPTER/adapter_config.json")
"$PY" -m sglang.launch_server --model-path "$BASE" --host 127.0.0.1 --port $PORT \
  --max-running-requests 1 --cuda-graph-max-bs 1 --mem-fraction-static 0.45 --context-length 4096 \
  --enable-lora --lora-paths "chall=$ADAPTER" --max-lora-rank "$R" --served-model-name coach > "$LOG" 2>&1 &
PID=$!
up=no
for i in $(seq 1 160); do
  curl -s --max-time 2 "http://127.0.0.1:$PORT/health" >/dev/null && { up=yes; break; }
  kill -0 $PID 2>/dev/null || { echo "SGLANG_FAIL server exited"; tail -20 "$LOG"; exit 7; }
  sleep 3
done
[ $up = yes ] || { echo "SGLANG_FAIL not healthy in 8 min"; kill $PID; exit 8; }
t0=$(date +%s.%N)
code=$(curl -s -o "$OUT/sglang-lora-reply.json" -w '%{http_code}' --max-time 120 "http://127.0.0.1:$PORT/generate" \
  -H 'Content-Type: application/json' \
  -d '{"text":"Rewrite clearly: pls fix teh bug in login page its broken since yesterday","lora_path":"chall","sampling_params":{"max_new_tokens":64,"temperature":0}}')
t1=$(date +%s.%N)
echo "SGLANG_LORA http=$code sec=$(python3 -c "print(round($t1-$t0,3))")"
kill $PID; sleep 3; kill -9 $PID 2>/dev/null
[ "$code" = 200 ]
