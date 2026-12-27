#!/bin/bash
set -u
ROOT=/mnt/c/cluster/prompt-coach
ST=$ROOT/ops/state; mkdir -p "$ST"
kv() { echo "$1=$2"; }
TS=100.100.0.10
kv WSL_USER "$(whoami)"; kv WSL_HOME "$HOME"
if [ -f "$HOME/ft/bin/activate" ]; then
  source "$HOME/ft/bin/activate"; kv FT_VENV yes; else kv FT_VENV no; fi
kv PY "$(python -V 2>&1 | tr ' ' '_')"
python - <<'PY'
import importlib.metadata as md, importlib.util as u
for d in ["torch","transformers","trl","peft","unsloth","unsloth_zoo","datasets","accelerate","sentence-transformers","safetensors","numpy","gguf","sentencepiece","pytest","huggingface_hub"]:
    try: v = md.version(d)
    except Exception: v = "missing"
    print(f"PKG_{d.upper().replace('-','_')}={v}")
try:
    import torch; print(f"CUDA={torch.cuda.is_available()}")
except Exception as e: print("CUDA=error")
try:
    import transformers.models.qwen3_5 as _q; print("TF_QWEN35=yes")
except Exception: print("TF_QWEN35=no")
try:
    import trl; print(f"TRL_KTO_TOP={hasattr(trl,'KTOTrainer')}")
except Exception: print("TRL_KTO_TOP=error")
PY
reach() { timeout 4 bash -c "</dev/tcp/$1/$2" 2>/dev/null && echo yes || echo no; }
HOSTIP=$(ip route | awk '/default/{print $3; exit}')
kv TS_SSH_FROM_WSL "$(reach $TS 22)"; kv HOST_IP "$HOSTIP"; kv HOST_SSH_FROM_WSL "$(reach "$HOSTIP" 22)"
PCH=$TS; [ "$(reach $TS 22)" = yes ] || PCH=$HOSTIP
kv PC_HOST "$PCH"
kv WRITER_8082 "$(curl -s -m 5 -o /dev/null -w '%{http_code}' "http://$PCH:8082/health")"
kv PCLLAMA_8080 "$(curl -s -m 5 -o /dev/null -w '%{http_code}' "http://$PCH:8080/health")"
printf 'COACH_PC_HOST=%s\nCOACH_WRITER_URL=http://%s:8082/v1\n' "$PCH" "$PCH" > "$ST/pc.env"
kv NVSMI "$(nvidia-smi --query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader,nounits 2>&1 | tr -d ' ' | head -1)"
kv GIT "$(command -v git >/dev/null && git --version | tr ' ' '_' || echo missing)"
kv DISK_HOME_FREE_GB "$(df -BG --output=avail "$HOME" | tail -1 | tr -dc 0-9)"
SB=""
for d in "$HOME"/.cache/huggingface/hub/models--*/snapshots/* /mnt/c/models/hf/* /mnt/c/models/hf/*/* "$HOME"/coach/base/* "$HOME"/models/*; do
  [ -f "$d/config.json" ] || continue
  ls "$d"/*.safetensors >/dev/null 2>&1 || continue
  sz=$(du -sLk "$d" 2>/dev/null | cut -f1)
  echo "HF_BASE_FOUND=$d ${sz}KB"
  case "$(echo "$d" | tr 'A-Z' 'a-z')" in *qwen*) [ "${sz:-99999999}" -lt 9000000 ] && [ -z "$SB" ] && SB=$d;; esac
done
kv SMALL_BASE "${SB:-none}"
CONV=""
for f in "$HOME"/coach/llama.cpp-src/convert_lora_to_gguf.py "$HOME"/llama.cpp/convert_lora_to_gguf.py /mnt/c/cluster/llama.cpp/convert_lora_to_gguf.py; do
  [ -f "$f" ] || continue
  dir=$(dirname "$f")
  if grep -rqs "Qwen3_5ForConditionalGeneration" "$dir/conversion" "$dir/convert_hf_to_gguf.py"; then CONV=$dir; break; fi
done
kv CONVERTER "${CONV:-none}"
kv SGLANG_VENV "$(ls -d "$HOME"/plan40-sglang/*/bin/python 2>/dev/null | head -1 || true)"
sc=yes; for m in models--sentence-transformers--all-MiniLM-L6-v2 models--cross-encoder--nli-deberta-v3-base; do [ -d "$HOME/.cache/huggingface/hub/$m" ] || sc=no; done
kv SCORERS_CACHED $sc
kv BASE_4B_HF "$( [ -f /mnt/c/models/prompt-coach/qwen3.5-4b/hf/config.json ] && echo yes || echo no)"
kv LAB_TESTS "$(cd $ROOT/lab && timeout 300 python -m pytest -q -p no:cacheprovider 2>&1 | tail -1 | tr ' ' '_')"
