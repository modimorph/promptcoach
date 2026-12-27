#!/bin/bash
EXE=/Applications/PromptCoach.app/Contents/MacOS/PromptCoach
HB=$HOME/.config/prompt-coach/heartbeat
pid=$(pgrep -xf "$EXE" | head -1)
[ -z "$pid" ] && exit 0
et=$(ps -o etime= -p "$pid" | tr -d ' ')
case "$et" in *-*|*:*:*) age=9999;; *) m=${et%%:*}; s=${et##*:}; age=$((10#$m*60+10#$s));; esac
[ "$age" -lt 40 ] && exit 0
mt=$(stat -f %m "$HB" 2>/dev/null || echo 0)
if [ $(( $(date +%s) - mt )) -gt 12 ]; then
  echo "$(date '+%F %T') heartbeat stale, kill -9 $pid" >> $HOME/cluster/prompt-coach/logs/coach-watchdog.log
  kill -9 "$pid"
fi
