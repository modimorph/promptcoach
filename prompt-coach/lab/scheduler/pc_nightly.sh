#!/bin/bash
set -u
ROOT=/mnt/c/cluster/prompt-coach
export COACH_OVERLAY=$ROOT/lab/config.pc.toml
export COACH_ADAPTER_DIR=$HOME/coach/adapters
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1
mkdir -p "$ROOT/logs" "$COACH_ADAPTER_DIR"
LOG="$ROOT/logs/nightly-$(date +%F).log"
HM=$((10#$(date +%H) * 60 + 10#$(date +%M)))
if [ "$HM" -lt 1135 ] || [ "$HM" -ge 1290 ]; then echo "$(date '+%F %T %z') outside 18:55-21:30: skipped" >>"$LOG"; exit 0; fi
if grep -qx "$(date +%F)" "$ROOT/lab/skip-dates.txt" 2>/dev/null; then echo "$(date '+%F %T %z') skip date: no nightly tonight (lab/skip-dates.txt)" >>"$LOG"; exit 0; fi

source "$HOME/ft/bin/activate" || { echo "no ~/ft venv" >>"$LOG"; exit 1; }
cd "$ROOT/lab" || exit 1
for attempt in 1 2 3; do
  echo "== $(date '+%F %T %z') attempt $attempt" >>"$LOG"
  python -m coachlab.nightly run --max-attempts 3 >>"$LOG" 2>&1
  rc=$?
  case $rc in
    0) echo "finished" >>"$LOG"; break ;;
    3) echo "another run holds the lock" >>"$LOG"; break ;;
    4) echo "stopped (window, guard or early stop); see state.json" >>"$LOG"; break ;;
    *) echo "rc=$rc, retry in 60 s" >>"$LOG"; sleep 60 ;;
  esac
done
