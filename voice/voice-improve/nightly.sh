#!/bin/bash
set -u
ROOT=/mnt/c/cluster/voice-improve
LOGDIR=$ROOT/logs
mkdir -p "$LOGDIR" "$ROOT/state"
LOG="$LOGDIR/queue-$(date +%F).log"
say() { echo "$(date '+%F %T %z') $*" >>"$LOG"; }
DRY=""
if [ -f "$ROOT/state/DRYRUN" ]; then
  if grep -q nolive "$ROOT/state/DRYRUN"; then NL="--ignore-live"; else NL=""; fi
  rm -f "$ROOT/state/DRYRUN"; DRY="--dry-run $NL"; LOG="$LOGDIR/queue-dryrun-$(date +%F-%H%M).log"
  say "dry run requested (flag consumed)"
fi
PERIOD=$(date +%Y%m%d)
if [ -n "$DRY" ]; then rm -rf "$ROOT/state/queue/dryrun/$PERIOD"; fi
HM=$((10#$(date +%H) * 60 + 10#$(date +%M)))
if [ -z "$DRY" ]; then
  if [ "$HM" -lt 1075 ] || [ "$HM" -ge 1430 ]; then say "outside 17:55-23:50: skipped"; exit 0; fi
  if grep -qx "$(date +%F)" "$ROOT/skip-dates.txt" 2>/dev/null; then say "skip date: no queue tonight"; exit 0; fi
fi
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1
export VI_CONFIG="$ROOT/config.toml"
cd "$ROOT" || exit 1
for attempt in 1 2 3; do
  say "== attempt $attempt $DRY"
  python3 "$ROOT/queue/run.py" $DRY >>"$LOG" 2>&1
  rc=$?
  case $rc in
    0) say "finished"; break ;;
    3) say "another run holds the lock"; break ;;
    4) say "stopped (deadline, guard or no wrap); see state.json"; break ;;
    *) say "rc=$rc, retry in 60 s"; sleep 60 ;;
  esac
done
if [ -z "$DRY" ]; then say "== voice reload check"; python3 "$ROOT/queue/voice_unload.py" reload --if-unloaded --reason after-run >>"$LOG" 2>&1; fi
if [ -n "$DRY" ]; then SD="dryrun"; AR="--dry-run"; else SD="runs"; AR=""; fi
say "== after-run step (power/after_run.py $AR)"
python3 "$ROOT/power/after_run.py" --state "$ROOT/state/queue/$SD/$PERIOD/state.json" $AR >>"$LOG" 2>&1
say "after-run rc=$?"
exit 0
