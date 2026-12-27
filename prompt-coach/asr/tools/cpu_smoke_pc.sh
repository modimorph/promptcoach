#!/bin/bash
set -u
export CUDA_VISIBLE_DEVICES="" HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 OMP_NUM_THREADS=8 MKL_NUM_THREADS=8
PY=""; for c in "$HOME/asr/bin/python" "$HOME/ft/bin/python"; do
  if [ -x "$c" ] && "$c" -c "import torch, transformers, peft" 2>/dev/null; then PY="$c"; break; fi; done
ASR=/mnt/c/cluster/prompt-coach/asr; OUT=$ASR/runs/cpu-smoke; mkdir -p "$OUT"; cd "$ASR"
echo "python $PY"
"$PY" - <<'PYEOF'
import json, time
from pathlib import Path
from asrlab import store
from asrlab.hfasr import HFASR
rows = store.read_jsonl(Path("runs/b6/eval.jsonl"))[:2]
t = time.time(); m = HFASR(device="cpu", dtype="float32"); print(f"load {time.time() - t:.0f} s")
for r in rows:
    t = time.time(); hyp = m.transcribe_file(r["audio"], language="English")
    from asrlab import audio as A
    w = A.load(r["audio"])
    good, bad = m.logprob(w, r["text"]), m.logprob(w, "Completely different words here today.")
    print(json.dumps({"ref": r["text"], "hyp": hyp, "lp_ref": round(good, 2), "lp_wrong": round(bad, 2), "secs": round(time.time() - t)}))
    assert good > bad, "teacher-forced score must prefer the true text"
b = m.build(A.load(rows[0]["audio"]), rows[0]["text"])
n_lab = int((b["labels"] != -100).sum()); n_tgt = m.target_ids(rows[0]["text"]).shape[1]
print("labels on target only:", n_lab == n_tgt, n_lab)
PYEOF
head -3 runs/b6/new.jsonl > "$OUT/new3.jsonl"; sed -n 1,3p runs/b6/replay.jsonl > "$OUT/rep3.jsonl"
"$PY" -m asrlab.train_lora --new "$OUT/new3.jsonl" --replay "$OUT/rep3.jsonl" --ratio 1 --canary --steps 2 --accum 1 \
   --device cpu --dtype float32 --out "$OUT/lora" 2>&1 | grep -v -i warn | tail -22
"$PY" -m asrlab.parity sketch-hf /mnt/c/models/asr/qwen3-asr-1.7b-hf --names runs/b6/names.json --out "$OUT/sketch-hf-base.json"
echo CPU_SMOKE_DONE
