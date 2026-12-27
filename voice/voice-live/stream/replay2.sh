#!/bin/bash
cd "$HOME/cluster/voice-live"
TAG=$1; shift
L="$HOME/cluster/voice-live/stream/.selftest.lock"; until mkdir "$L" 2>/dev/null; do sleep 5; done; trap 'rmdir "$L"' EXIT
for ps in "$@"; do p=${ps%%:*}; s=${ps#*:}
  D="stream/runs/replay_${TAG}_${p}_${s}"; rm -rf "$D"
  timeout 300 .venv/bin/python live/live.py --preset "$p" --in "sessions/${s}/mic.wav" --out "file:$D.out.wav" --mode LIVE --panel-hosts "" --session-dir "$D" > "$D.log" 2>&1
  .venv/bin/python stream/replay_score.py "$D" --label "${TAG}_${p}_${s}" | python3 -c "import sys,json;d=json.loads(sys.stdin.read());print({k:d[k] for k in ['label','start_lat_s','chunks','words_per_chunk_median','start_raw','guard','changed','b2plus','b2plus_rubric','meaning_ok','gaps_over_500','mid_speech_gaps_over_500','lag_p50_s','lag_last_s','lag_max_s','seconds']}, flush=True)"
done
