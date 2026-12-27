#!/bin/bash
set -eu
SRC="$HOME/cluster/voice-improve"
EXTRA=()
if [ "${1:-}" = "--autopilot" ]; then EXTRA=(--exclude='./config.toml' --exclude='./autopilot' --exclude='./ops/mic_state' --exclude='./ops/mic_push.log'); fi
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
COPYFILE_DISABLE=1 tar -C "$SRC" --exclude='./reports' --exclude='./data' --exclude='./state' --exclude='__pycache__' \
    --exclude='.pytest_cache' --exclude="*.pyc" --exclude="._*" --exclude='*.bak*' --exclude='.DS_Store' ${EXTRA[@]+"${EXTRA[@]}"} -cf "$TMP/vi.tar" .
ssh pc 'powershell -NoProfile -Command "New-Item -ItemType Directory -Force C:\cluster\voice-improve | Out-Null"'
scp -q "$TMP/vi.tar" 'pc:C:/cluster/voice-improve/_push.tar'
ssh pc 'Set-Location C:\cluster\voice-improve; tar -xf _push.tar; Remove-Item _push.tar'
echo "pushed $(tar -tf "$TMP/vi.tar" | grep -vc '/$') files to C:\\cluster\\voice-improve"
