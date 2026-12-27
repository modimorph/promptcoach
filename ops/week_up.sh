#!/bin/bash
set -u
OPS="$(cd "$(dirname "$0")" && pwd)"
END=$(date -j -f '%Y-%m-%d %H:%M' '2026-11-26 19:00' +%s)
FAIL="$HOME/control-room/research/prompt-coach/FAILURES.md"
log() { echo "$(date '+%F %T %z') week_up: $*"; }
log "start pid $$"
while [ "$(date +%s)" -lt "$END" ]; do
  if ssh -o ConnectTimeout=10 -o BatchMode=yes pc "echo ok" 2>/dev/null | tr -d '\r' | grep -q ok; then
    [ -z "${SEEN:-}" ] && { SEEN=1; log "PC up; waiting 5 min so the 24x7 waiter (ops/pc/apply_when_up.sh) pushes first"; sleep 300; }
    out=$(bash "$OPS/pc_up_chain.sh" push 2>&1); rc=$?
    log "push rc=$rc: $(echo "$out" | tail -1)"
    if [ $rc -eq 0 ]; then
      reg=$(ssh -o ConnectTimeout=15 pc "powershell -NoProfile -ExecutionPolicy Bypass -File C:\\cluster\\prompt-coach\\serve\\pc\\install-daylab-task.ps1" 2>&1 | tr -d '\r' | grep -v -e '^#< CLIXML' -e '^<Objs ')
      log "register: $reg"
      chk=$(ssh -o ConnectTimeout=15 pc "schtasks /query /tn cluster-coach-daylab /fo list" 2>&1 | tr -d '\r' | grep -E 'TaskName|Next Run|Status')
      log "query: $(echo "$chk" | tr '\n' ' ')"
      if echo "$chk" | grep -q cluster-coach-daylab; then log "done"; exit 0; fi
      echo "| $(date '+%F %H:%M %z') | week / daylab task | registration not visible after install | ops/logs/week_up.log | retry in 10 min | open |" >> "$FAIL"
    fi
    sleep 600
  else
    sleep 300
  fi
done
log "deadline reached without a push"; exit 1
