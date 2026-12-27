#!/bin/bash
set -u
ROOT=/mnt/c/cluster/voice-improve
CFG=$ROOT/config.night.toml
LOG=$ROOT/logs/night-20261123.log
mkdir -p "$ROOT/logs"
say() { echo "$(date '+%F %T %z') wrapper: $*" >>"$LOG"; }
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1
END=$(date -d "2026-11-24 10:30" +%s)
for attempt in $(seq 1 30); do
  [ "$(date +%s)" -ge "$END" ] && { say "hard end reached"; break; }
  say "driver attempt $attempt"
  python3 "$ROOT/queue/night_run.py" --config "$CFG" >>"$LOG" 2>&1
  rc=$?
  say "driver rc=$rc"
  case $rc in
    0) break ;;
    3) say "another driver holds the lock"; break ;;
    *) sleep 60 ;;
  esac
done
say "final voice reload check"
python3 "$ROOT/queue/voice_unload.py" reload --if-unloaded --reason night-end --config "$CFG" >>"$LOG" 2>&1
say "exit"
exit 0
