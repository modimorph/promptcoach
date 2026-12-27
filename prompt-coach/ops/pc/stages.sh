#!/bin/bash
set -u
ROOT=/mnt/c/cluster/prompt-coach

source "$HOME/ft/bin/activate" || { echo "STAGE_ERROR no ~/ft venv"; exit 7; }
export COACH_OVERLAY=$ROOT/lab/config.pc.toml
export COACH_ADAPTER_DIR=$HOME/coach/adapters
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1
if [ "${1:-}" = smoke ]; then
  shift
  export COACH_OVERLAY=$ROOT/lab/config.pc.toml:$ROOT/lab/config.smoke.toml
  export COACH_ADAPTER_DIR=$HOME/coach/adapters-smoke
fi

[ -f "$ROOT/ops/state/pc.env" ] && . "$ROOT/ops/state/pc.env"
export COACH_WRITER_URL COACH_PC_HOST 2>/dev/null
mkdir -p "$COACH_ADAPTER_DIR" "$ROOT/logs"
cd "$ROOT/lab" || exit 7
exec python "$ROOT/ops/pc/stages.py" "$@"
