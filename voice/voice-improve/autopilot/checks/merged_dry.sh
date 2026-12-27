#!/bin/bash
set -u
cd "$HOME/cluster/voice-improve" || exit 2
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
sed -e "s#^root = .*#root = \"$T\"#" -e "s#^state_dir = .*#state_dir = \"$T/q\"#" config.merged.toml > "$T/c.toml"
python3 queue/run.py --dry-run --fake-start 19:00 --ignore-live --config "$T/c.toml" --period apcheck > "$T/out" 2>&1
rc=$?
tail -2 "$T/out"
exit $rc
