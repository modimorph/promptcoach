#!/bin/bash
set -u
ROOT="$HOME/cluster/prompt-coach"
AUDIO="${AUDIO_ROOT:-$ROOT/data/audio}"
PC_DIR="${AUDIO_PC_DIR:-C:/cluster/prompt-coach/data/audio}"
DAYS="${AUDIO_DAYS:-30}"
DRY=0; [ "${1:-}" = "--dry-run" ] && DRY=1
STATE="$AUDIO/.last_sync"
[ -d "$AUDIO" ] || { echo "no audio dir"; exit 0; }
say() { echo "audio_maint $(date '+%F %T'): $*"; }

if [ $DRY = 0 ]; then
  find "$AUDIO" -type f -name '*.opus' -mtime +"$DAYS" -delete
  find "$AUDIO" -mindepth 1 -maxdepth 1 -type d -name '20??-??-??' -empty -delete
  find "$AUDIO/.staging" -type f -name '*.wav' -mtime +1 -delete 2>/dev/null
fi

if [ -f "$STATE" ]; then NEW=$(find "$AUDIO" -type f -name '*.opus' -newer "$STATE")
else NEW=$(find "$AUDIO" -type f -name '*.opus'); fi
N=$(printf '%s' "$NEW" | grep -c . || true)
if [ "$N" -gt 0 ]; then
  if [ $DRY = 1 ]; then say "dry-run: would sync $N file(s) to pc:$PC_DIR"; printf '%s\n' "$NEW" | sed "s#$AUDIO/##"
  else
    ssh -o ConnectTimeout=10 pc "echo ok" >/dev/null 2>&1 || { say "PC unreachable: $N file(s) wait for the next run"; exit 2; }
    TGZ=$(mktemp /tmp/coach-audio.XXXXXX)
    printf '%s\n' "$NEW" | sed "s#$AUDIO/##" | COPYFILE_DISABLE=1 tar -C "$AUDIO" -czf "$TGZ" -T - || { rm -f "$TGZ"; say "tar failed"; exit 3; }
    ssh pc "powershell -NoProfile -Command New-Item -ItemType Directory -Force -Path C:\cluster\prompt-coach\data\audio | Out-Null" || { rm -f "$TGZ"; exit 4; }
    scp -q "$TGZ" pc:C:/cluster/prompt-coach/data/audio-in.tgz || { rm -f "$TGZ"; say "scp failed"; exit 5; }
    ssh pc "tar -xzf C:\cluster\prompt-coach\data\audio-in.tgz -C C:\cluster\prompt-coach\data\audio; if (\$LASTEXITCODE -ne 0) { exit 1 }; Remove-Item C:\cluster\prompt-coach\data\audio-in.tgz" || { rm -f "$TGZ"; say "remote untar failed"; exit 6; }
    rm -f "$TGZ"
    date '+%Y-%m-%dT%H:%M:%S%z' > "$STATE"
    say "synced $N file(s)"
  fi
else
  [ $DRY = 0 ] && [ -f "$STATE" ] && date '+%Y-%m-%dT%H:%M:%S%z' > "$STATE" 2>/dev/null
  say "nothing new to sync"
fi

if [ $DRY = 0 ] && ssh -o ConnectTimeout=10 pc "echo ok" >/dev/null 2>&1; then
  PS='$d="C:\cluster\prompt-coach\data\audio"; if (Test-Path $d) { Get-ChildItem $d -Recurse -File -Filter *.opus | Where-Object { $_.LastWriteTime -lt (Get-Date).AddDays(-'$DAYS') } | Remove-Item -Force; Get-ChildItem $d -Directory | Where-Object { -not (Get-ChildItem $_.FullName -Recurse -File) } | Remove-Item -Force }'
  ENC=$(printf '%s' "$PS" | iconv -f UTF-8 -t UTF-16LE | base64 | tr -d '\n')
  ssh -n pc "powershell -NoProfile -EncodedCommand $ENC" 2>/dev/null || say "PC retention failed"
fi
exit 0
