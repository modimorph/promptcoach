#!/bin/bash
set -u
MODE="${1:-bf16}"
SV=/mnt/c/cluster/prompt-coach/serve
MODEL="${COACH_HF:-/mnt/c/models/prompt-coach/qwen3.5-4b/hf}"
PY=""
for v in "$HOME/plan40-sglang/.venv" "$HOME/plan40-sglang/venv" "$HOME/plan40-sglang/env"; do
  [ -x "$v/bin/python" ] && PY="$v/bin/python" && break; done
[ -n "$PY" ] || { echo "FAIL no SGLang venv under ~/plan40-sglang"; exit 3; }
[ -f "$MODEL/config.json" ] || { echo "FAIL no HF model at $MODEL (download = model engineer)"; exit 4; }
"$PY" -c "import sglang; print('sglang', sglang.__version__)" || exit 5
EXTRA=""
case "$MODE" in
  fp8) EXTRA="--quantization fp8" ;;
  ngram) EXTRA="--speculative-algorithm NGRAM --speculative-num-draft-tokens 4" ;;
  bf16) ;;
  *) echo "FAIL unknown mode $MODE"; exit 6 ;;
esac
Q=BF16; [ "$MODE" = fp8 ] && Q=FP8
PORT=30083
LOG=$SV/sglang-$MODE.log
"$PY" -m sglang.launch_server --model-path "$MODEL" --host 127.0.0.1 --port $PORT \
  --max-running-requests 1 --cuda-graph-max-bs 1 --mem-fraction-static 0.35 --context-length 4096 \
  --attention-backend flashinfer --served-model-name coach $EXTRA > "$LOG" 2>&1 &
PID=$!
for i in $(seq 1 120); do
  curl -s --max-time 2 "http://127.0.0.1:$PORT/health" >/dev/null && break
  kill -0 $PID 2>/dev/null || { echo "FAIL server exited"; tail -20 "$LOG"; exit 7; }
  sleep 3
done
python3 $SV/latency.py --url "http://127.0.0.1:$PORT" --arm "sglang-$MODE" --note "qwen3.5-4b $Q (in-WSL, no network, $MODE)" \
  --out $SV/results-sglang.jsonl
RC=$?
kill $PID; sleep 3; kill -9 $PID 2>/dev/null
exit $RC
