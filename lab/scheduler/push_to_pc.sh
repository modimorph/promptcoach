#!/bin/bash
set -u
ROOT="$HOME/cluster/prompt-coach"
ssh -o ConnectTimeout=10 pc "echo ok" >/dev/null 2>&1 || { echo "PC unreachable"; exit 2; }
ssh pc "powershell -NoProfile -Command New-Item -ItemType Directory -Force -Path C:\cluster\prompt-coach\data\clean,C:\cluster\prompt-coach\vendor,C:\cluster\prompt-coach\reservations,C:\cluster\prompt-coach\logs,C:\cluster\prompt-coach\state | Out-Null" || exit 3
COPYFILE_DISABLE=1 tar -C "$ROOT" --exclude '._*' --exclude '__pycache__' --exclude '.pytest_cache' -czf /tmp/coach-lab.tgz lab
scp -q /tmp/coach-lab.tgz pc:C:/cluster/prompt-coach/coach-lab.tgz || exit 4
ssh pc "tar -xzf C:\cluster\prompt-coach\coach-lab.tgz -C C:\cluster\prompt-coach" || exit 5
if [ -d "$ROOT/asr" ]; then
  COPYFILE_DISABLE=1 tar -C "$ROOT" --exclude '._*' --exclude '__pycache__' --exclude '.pytest_cache' --exclude 'asr/reports' --exclude 'asr/runs' --exclude 'asr/vocab' --exclude 'asr/queue' --exclude 'asr/models' --exclude 'asr/backup' --exclude 'asr/test' --exclude '*.opus' --exclude '*.wav' -czf /tmp/coach-asr.tgz asr
  scp -q /tmp/coach-asr.tgz pc:C:/cluster/prompt-coach/coach-asr.tgz || exit 9
  ssh pc "powershell -NoProfile -Command New-Item -ItemType Directory -Force -Path C:\cluster\prompt-coach\asr | Out-Null"
  ssh pc "tar -xzf C:\cluster\prompt-coach\coach-asr.tgz -C C:\cluster\prompt-coach" || exit 10
fi
scp -q "$ROOT/data/clean/prompts.jsonl" "$ROOT/data/clean/events.jsonl" pc:C:/cluster/prompt-coach/data/clean/ || exit 6
if ls "$ROOT"/data/labels/*/labels.jsonl >/dev/null 2>&1; then
  for d in "$ROOT"/data/labels/*/; do n=$(basename "$d"); [ -f "$d/labels.jsonl" ] || continue
    ssh pc "powershell -NoProfile -Command New-Item -ItemType Directory -Force -Path C:\cluster\prompt-coach\data\labels\$n | Out-Null"
    scp -q "$d"/items.jsonl "$d"/key.jsonl "$d"/labels.jsonl "pc:C:/cluster/prompt-coach/data/labels/$n/" || exit 8
  done
fi
if ls "$ROOT"/data/asr/*.jsonl >/dev/null 2>&1; then
  ssh pc "powershell -NoProfile -Command New-Item -ItemType Directory -Force -Path C:\cluster\prompt-coach\data\asr | Out-Null"
  for f in gold.jsonl span-labels.jsonl heldout.lock.json; do
    [ -f "$ROOT/data/asr/$f" ] && { scp -q "$ROOT/data/asr/$f" pc:C:/cluster/prompt-coach/data/asr/ || exit 9; }
  done
fi
scp -q "$HOME/cluster/harness/gpuguard.py" pc:C:/cluster/prompt-coach/vendor/gpuguard.py || exit 7
ls "$HOME"/cluster/reservations/*.json >/dev/null 2>&1 && scp -q "$HOME"/cluster/reservations/*.json pc:C:/cluster/prompt-coach/reservations/
echo "pushed $(date '+%F %T')"
