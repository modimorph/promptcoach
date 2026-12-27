#!/bin/bash
set -u
P=$1; OUT=$2
ROOT=/mnt/c/cluster/prompt-coach
BASE=${COACH_BASE_DIR:-/home/user/coach/base/qwen3.5-4b}
bash "$ROOT/ops/pc/convert.sh" "$ROOT/state/runs/$P/state.json" "$BASE" "$OUT"
[ -s "$OUT/lora-f16.gguf" ] || [ -s "$OUT/merged-f16.gguf" ]
