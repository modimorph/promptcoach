#!/bin/bash
cd "$HOME/cluster/voice-live"
TAG=$1; shift
L="$HOME/cluster/voice-live/stream/.selftest.lock"; until mkdir "$L" 2>/dev/null; do sleep 5; done; trap 'rmdir "$L"' EXIT
for p in "$@"; do for s in 18-03-32 18-04-08 18-05-03; do
  D="stream/runs/replay_${TAG}_${p}_${s}"; rm -rf "$D"
  timeout 200 .venv/bin/python live/live.py --preset "$p" --in "sessions/2026-11-21_${s}/mic.wav" --out "file:$D.out.wav" --mode LIVE --panel-hosts "" --session-dir "$D" > "$D.log" 2>&1
  .venv/bin/python stream/replay_score.py "$D" --label "${TAG}_${p}_${s}"
done; done
