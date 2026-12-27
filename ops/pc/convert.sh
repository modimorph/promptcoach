#!/bin/bash
set -u
STATE=$1; BASE=$2; OUT=$3
ROOT=/mnt/c/cluster/prompt-coach
SRC=$HOME/coach/llama.cpp-src

source "$HOME/ft/bin/activate" || { echo "CONVERT_ERROR no venv"; exit 7; }
export PYTHONPATH=$SRC/gguf-py:$SRC
ADAPTER=$(python -c "import json,sys; print(json.load(open(sys.argv[1]))['done']['train']['adapter'])" "$STATE") || { echo "CONVERT_ERROR no train result in $STATE"; exit 4; }
mkdir -p "$OUT"
BASEF16=${4:-/mnt/c/models/prompt-coach/qwen3.5-4b/gguf/Qwen3.5-4B-F16.gguf}
mkdir -p "$(dirname "$BASEF16")"
echo "adapter $ADAPTER"
python "$ROOT/ops/pc/lora_filter.py" "$ADAPTER" "$OUT/adapter-filtered"
python "$SRC/convert_lora_to_gguf.py" --base "$BASE" --outtype f16 --outfile "$OUT/lora-f16.gguf" "$OUT/adapter-filtered" > "$OUT/lora.log" 2>&1
LORA_RC=$?; tail -3 "$OUT/lora.log"
if [ -s "$BASEF16" ]; then BASEF16_RC=0; else
  python "$SRC/convert_hf_to_gguf.py" "$BASE" --outtype f16 --outfile "$BASEF16" > "$OUT/basef16.log" 2>&1; BASEF16_RC=$?; tail -2 "$OUT/basef16.log"; fi
MH=$HOME/coach/merged/$(basename "$OUT")
python "$ROOT/ops/pc/merge_lora.py" --base "$BASE" --adapter "$ADAPTER" --out "$MH"; MERGE_RC=$?
MERGED_RC=9
if [ $MERGE_RC = 0 ]; then
  python "$SRC/convert_hf_to_gguf.py" "$MH" --outtype f16 --outfile "$OUT/merged-f16.gguf" > "$OUT/merged.log" 2>&1; MERGED_RC=$?; tail -2 "$OUT/merged.log"
  [ $MERGED_RC = 0 ] && rm -rf "$MH"
fi
{ echo "LORA_RC=$LORA_RC"; echo "BASEF16_RC=$BASEF16_RC"; echo "MERGE_RC=$MERGE_RC"; echo "MERGED_RC=$MERGED_RC"; } | tee "$OUT/convert.env"
