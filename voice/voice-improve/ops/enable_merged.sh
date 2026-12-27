#!/bin/bash
set -eu
D="$HOME/cluster/voice-improve"; cd "$D"
if [ "${1:-}" = "--undo" ]; then
  cp config.toml.bak-merged config.toml; ops/push.sh; ssh pc 'powershell -NoProfile -File C:\cluster\voice-improve\pc\coach_tasks.ps1 -Action enable'; exit 0
fi
cp config.toml config.toml.bak-merged
cp config.merged.toml config.toml
ops/push.sh
ssh pc 'powershell -NoProfile -File C:\cluster\voice-improve\pc\coach_tasks.ps1 -Action disable'
echo "merged mode on. Tonight's nightly reads config.toml with merged = true."
