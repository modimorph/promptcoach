#!/bin/bash
set -u
ROOT="$HOME/cluster/prompt-coach"
PY="$ROOT/.venv/bin/python"
LOG="$ROOT/logs/mac-daily-$(date +%F).log"
mkdir -p "$ROOT/logs"
exec >>"$LOG" 2>&1
echo "== $(date '+%F %T %z') mac_daily start"
python3 "$ROOT/tools/resv_skip.py" restore
cd "$ROOT/lab" || exit 1
"$PY" -m coachlab.harvest || { echo "harvest failed"; exit 1; }
"$PY" -m coachlab.clean || { echo "clean failed"; exit 1; }
bash "$ROOT/lab/scheduler/push_to_pc.sh" || echo "push skipped or failed (PC down?): the PC run uses the last pushed data"
bash "$ROOT/lab/scheduler/audio_maint.sh" || echo "audio sync or retention incomplete (PC down?)"
echo "== $(date '+%F %T %z') mac_daily end"
