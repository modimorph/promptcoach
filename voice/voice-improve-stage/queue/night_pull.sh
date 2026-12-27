#!/bin/bash
P="/Users/user/control-room/logs/voice-training-fix-20261123-progress.md"
T=$(mktemp); scp -q "pc:C:/cluster/voice-improve/logs/night-20261123.stages.log" "$T" || { echo "pull failed"; exit 1; }
tr -d '\r' < "$T" | while IFS= read -r l; do grep -qxF "$l" "$P" || echo "$l" >> "$P"; done
rm -f "$T"; grep '^STAGE|' "$P" | tail -12
