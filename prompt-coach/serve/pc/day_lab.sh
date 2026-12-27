#!/bin/bash
set -u
ROOT=/mnt/c/cluster/prompt-coach
export COACH_OVERLAY=$ROOT/lab/config.pc.toml
mkdir -p "$ROOT/logs"
LOG="$ROOT/logs/daylab-$(date +%F).log"
PY=python3
if grep -qx "$(date +%F)" "$ROOT/lab/skip-dates.txt" 2>/dev/null; then echo "$(date '+%F %T %z') skip date: no day lab today (lab/skip-dates.txt)" >>"$LOG"; exit 0; fi
"$PY" -c 'import tomllib' 2>/dev/null || { [ -f "$HOME/ft/bin/activate" ] && source "$HOME/ft/bin/activate" && PY=python; }
"$PY" -c 'import tomllib' 2>/dev/null || { echo "$(date '+%F %T') no python >= 3.11 with tomllib" >>"$LOG"; exit 2; }
cd "$ROOT/serve/pc" || exit 2
echo "== $(date '+%F %T %z') day_lab start" >>"$LOG"
"$PY" day_lab.py "$@" >>"$LOG" 2>&1
rc=$?
echo "== $(date '+%F %T %z') day_lab rc=$rc" >>"$LOG"
exit $rc
