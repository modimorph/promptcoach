#!/bin/bash
ROOT="$HOME/cluster/prompt-coach"; LOG="$ROOT/ops/logs/apply-24x7.log"; mkdir -p "$ROOT/ops/logs"
END=$(date -j -f "%Y-%m-%d %H:%M" "2026-11-27 23:00" +%s)
echo "== $(date '+%F %T %z') waiting for the PC" >>"$LOG"
while [ "$(date +%s)" -lt "$END" ]; do
  if ssh -o ConnectTimeout=8 -o BatchMode=yes pc "echo up" >/dev/null 2>&1; then
    sleep 60
    echo "== $(date '+%F %T %z') PC up, pushing" >>"$LOG"
    bash "$ROOT/lab/scheduler/push_to_pc.sh" >>"$LOG" 2>&1 || { echo "push failed, retry" >>"$LOG"; sleep 60; continue; }
    ssh pc "powershell -NoProfile -Command New-Item -ItemType Directory -Force -Path C:\cluster\prompt-coach\serve\pc,C:\cluster\prompt-coach\serve\proxy,C:\cluster\prompt-coach\ops\pc,C:\cluster\prompt-coach\lab\scheduler | Out-Null" >>"$LOG" 2>&1
    scp -q "$ROOT"/serve/pc/*.ps1 pc:C:/cluster/prompt-coach/serve/ \
      && scp -q "$ROOT/serve/proxy/coach_proxy.py" pc:C:/cluster/prompt-coach/serve/proxy/ \
      && scp -q "$ROOT/ops/pc/apply-24x7.ps1" pc:C:/cluster/prompt-coach/ops/pc/ \
      && scp -q "$ROOT/lab/scheduler/pc_nightly.sh" pc:C:/cluster/prompt-coach/lab/scheduler/ || { echo "scp failed, retry" >>"$LOG"; sleep 60; continue; }
    ssh pc "powershell -NoProfile -ExecutionPolicy Bypass -File C:\cluster\prompt-coach\ops\pc\apply-24x7.ps1" >>"$LOG" 2>&1 && { echo "== $(date '+%F %T %z') applied" >>"$LOG"; exit 0; }
    echo "apply rc!=0, retry in 120 s" >>"$LOG"; sleep 120
  else
    sleep 60
  fi
done
echo "== $(date '+%F %T %z') gave up (27 Nov)" >>"$LOG"
