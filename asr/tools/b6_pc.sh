#!/bin/bash
set -eu
LS="$1"
PY=""
for c in "$HOME/asr/bin/python" "$HOME/ft/bin/python"; do
  if [ -x "$c" ] && "$c" -c "import torch, transformers, peft" 2>/dev/null; then PY="$c"; break; fi
done
[ -n "$PY" ] || { echo "no venv with torch, transformers, peft"; exit 1; }
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
ROOT=/mnt/c/cluster/prompt-coach/asr; OUT=$ROOT/runs/b6; mkdir -p "$OUT"
cd "$ROOT"
"$PY" - "$LS" "$OUT" <<'PYEOF'
import sys
from pathlib import Path
from asrlab import public as P
src = Path(sys.argv[1])
if src.is_dir():
    rows = P.librispeech(src)
else:
    from asrlab import store
    rows = store.read_jsonl(src)
    for r in rows:
        r["audio"] = str(src.parent / r["audio"])
tr, ev = P.split_by_speaker(rows, 0.5)
print("train speakers", sorted({r["speaker"] for r in tr}), "eval speakers", sorted({r["speaker"] for r in ev}))
out = Path(sys.argv[2])
P.write(P.sample(tr, 120, 1), out / "new.jsonl")
P.write(P.sample([r for r in tr if r not in P.sample(tr, 120, 1)], 240, 2), out / "replay.jsonl")
P.write(P.sample(ev, 100, 3), out / "eval.jsonl")
print(len(rows), "rows; new 120, replay 240, eval 100 (held-out speakers)")
PYEOF
[ "${B6_DRY:-0}" = "1" ] && { echo "B6_DRY: manifests only"; exit 0; }
date; nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader
"$PY" -m asrlab.train_lora --new "$OUT/new.jsonl" --replay "$OUT/replay.jsonl" --ratio 1 --canary --steps ${STEPS:-150} \
  --lr 2e-4 --accum 4 --out "$OUT/canary" 2>&1 | grep -v Warning | tail -25
"$PY" -m asrlab.pc_transcribe "$OUT/eval.jsonl" "$OUT/pc-base.json"
"$PY" -m asrlab.pc_transcribe "$OUT/eval.jsonl" "$OUT/pc-adapter.json" --adapter "$OUT/canary/adapter"
"$PY" -m asrlab.parity sketch-hf /mnt/c/models/asr/qwen3-asr-1.7b-hf --names "$ROOT/runs/b6/names.json" --out "$OUT/sketch-hf-base.json"
"$PY" -m asrlab.parity sketch-hf /mnt/c/models/asr/qwen3-asr-1.7b-hf --names "$ROOT/runs/b6/names.json" --adapter "$OUT/canary/adapter" --out "$OUT/sketch-hf-adapter.json"
mkdir -p "$OUT/eval-opus"
"$PY" - "$OUT" <<'PYEOF'
import json, sys
from pathlib import Path
from asrlab import audio as A, store
out = Path(sys.argv[1]); rows = []
for r in store.read_jsonl(out / "eval.jsonl"):
    A.opus_roundtrip(r["audio"], out / "eval-opus" / (r["key"] + ".opus"))
    rows.append({"key": r["key"], "audio": r["key"] + ".opus", "text": r["text"]})
(out / "eval-opus" / "manifest.jsonl").write_text("".join(json.dumps(x) + "\n" for x in rows))
PYEOF
"$PY" -m asrlab.pc_transcribe "$OUT/eval-opus/manifest.jsonl" "$OUT/pc-adapter-opus.json" --adapter "$OUT/canary/adapter"
date; touch "$OUT/B6_PC_DONE"; echo B6_PC_DONE
