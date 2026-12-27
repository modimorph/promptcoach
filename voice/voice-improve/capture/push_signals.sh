#!/bin/bash
set -eu
L="$HOME/cluster/voice-live/logs"
n=0
ssh pc 'New-Item -ItemType Directory -Force C:\cluster\voice-improve\inbox | Out-Null'
for f in $(find "$L" -maxdepth 1 \( -name "telemetry-*.jsonl" -o -name "signals-*.jsonl" \) -mtime -2); do
  [ -f "$f" ] || continue
  scp -q "$f" "pc:C:/cluster/voice-improve/inbox/$(basename "$f")" && n=$((n+1))
done
echo "pushed $n text files"
