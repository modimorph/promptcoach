#!/bin/bash
set -u
ROOT=/mnt/c/cluster/prompt-coach; ASR=$ROOT/asr; Q=$ASR/queue
PY=""; for c in "$HOME/asr/bin/python" "$HOME/ft/bin/python"; do
  if [ -x "$c" ] && "$c" -c "import torch, transformers, peft" 2>/dev/null; then PY="$c"; break; fi; done
[ -n "$PY" ] || { echo "experiments: no venv with torch"; exit 1; }
left() { echo $(( $(date -d 23:40 +%s) - $(date +%s) )); }
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
cd "$ASR" || exit 1
for t in b6 b5; do
  [ -f "$Q/$t.todo" ] || continue
  L=$(left); [ "$L" -gt 300 ] || { echo "experiments: no time left for $t"; break; }
  OUT=$ASR/runs/$t; mkdir -p "$OUT"
  echo "experiments: $t start $(date '+%T'), limit ${L}s"
  case $t in
    b6) timeout "$L" bash "$ASR/tools/b6_pc.sh" "$ROOT/asr-data/b6say/manifest.jsonl" >"$OUT/log" 2>&1 ;;
    b5) DS=""; for d in earnings22-cleaned-aa voxpopuli-cleaned-aa streaming-dictation-asr; do
          if ls /mnt/c/models/asr/eval/$d/**/*.parquet /mnt/c/models/asr/eval/$d/*/*.parquet >/dev/null 2>&1 || \
             [ -n "$(find /mnt/c/models/asr/eval/$d -name '*.parquet' 2>/dev/null | head -1)" ]; then DS=$d; break; fi; done
        if [ -z "$DS" ]; then echo "b5: no 2026 real-speech set downloaded" >"$OUT/log"; false
        else timeout "$L" bash -c "'$PY' -m asrlab.hfdata /mnt/c/models/asr/eval/$DS '$OUT/set' -n 200 && \
             '$PY' -m asrlab.opus_cost '$OUT/set/manifest.jsonl' --backend hf -n 200 --out '$OUT/b5-$DS.json'" >"$OUT/log" 2>&1; fi ;;
  esac
  rc=$?
  if [ $rc -eq 0 ]; then mv "$Q/$t.todo" "$Q/$t.done"; else cp "$OUT/log" "$Q/$t.failed.log" 2>/dev/null; echo "experiments: $t rc=$rc"; fi
  echo "experiments: $t end $(date '+%T') rc=$rc"
done
