#!/bin/bash
cd "$HOME/cluster/voice-live"
S=$1; shift
L="$HOME/cluster/voice-live/stream/.selftest.lock"; until mkdir "$L" 2>/dev/null; do sleep 5; done; trap 'rmdir "$L"' EXIT
for cfg in "$@"; do read -r d m r <<< "$cfg"
  D="stream/runs/replay_sw_d${d}_m${m}_r${r}_${S}"; rm -rf "$D"
  timeout 300 .venv/bin/python live/live.py --preset smooth --playout-delay "$d" --max-clause "$m" --rate-min "$r" ${STEER:+--steer-gain $STEER} --in "sessions/${S}/mic.wav" --out "file:$D.out.wav" --mode LIVE --panel-hosts "" --session-dir "$D" > "$D.log" 2>&1
  .venv/bin/python stream/replay_score.py "$D" --label "sw_$cfg" --no-judge | python3 -c "import sys,json;d=json.loads(sys.stdin.read());print('$cfg',{k:d[k] for k in ['start_lat_s','chunks','gaps_over_500','mid_speech_gaps_over_500','lag_p50_s','lag_max_s','b2plus_rubric']}, flush=True)"
done
