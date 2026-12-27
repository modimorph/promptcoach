#!/bin/bash
cd "$HOME/cluster/voice-live"
SET=$1; shift
L="$HOME/cluster/voice-live/stream/.selftest.lock"
until mkdir "$L" 2>/dev/null; do sleep 5; done
trap 'rmdir "$L"' EXIT
for m in "$@"; do
  EXTRA=()
  [ "$m" != raw ] && EXTRA=(--stream-rewrite-url "${RW:-pc}")
  [ -n "$ASR" ] && EXTRA+=(--asr "$ASR")
  RTT=$(ping -c 3 -q 100.100.0.10 | tail -1 | cut -d/ -f5 | cut -d. -f1); .venv/bin/python stream/selftest.py "P_${m}_${SET}_$(date +%H%M)_rtt${RTT:-NA}${ASR:+_$ASR}${RW:+_rw$RW}" --set "$SET" -- --preset "$m" "${EXTRA[@]}" 2>&1 | grep '^{' | python3 -c "
import sys,json
for l in sys.stdin:
    d=json.loads(l); print({k:d.get(k) for k in ['label','chunks','start_lat','lag_end_p50','evs_p50','stutter250','gaps600','max_gap','b2up_rate','meaning_ok','fallbacks','fillers_heard','fillers_text','fillers_in']}, flush=True)"
  .venv/bin/python stream/presets_json.py > /dev/null
done
ping -c 3 -q 100.100.0.10 | tail -1
