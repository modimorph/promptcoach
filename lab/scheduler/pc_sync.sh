#!/bin/bash
set -u
ROOT=/mnt/c/cluster/prompt-coach
LOG="$ROOT/logs/sync-$(date +%F).log"
mkdir -p "$ROOT/logs"
exec >>"$LOG" 2>&1
echo "== $(date '+%F %T %z') sync check"
source "$HOME/ft/bin/activate" || { echo "no ~/ft venv"; exit 1; }
cd "$ROOT/lab" || exit 1
for f in prompts events; do
  p="$ROOT/data/clean/$f.jsonl"
  if [ -f "$p" ]; then echo "$f: $(wc -l < "$p") lines, modified $(date -r "$p" '+%F %T')"; else echo "$f: MISSING"; fi
done
[ -f "$ROOT/data/clean/events.jsonl" ] && python -m coachlab.schema validate "$ROOT/data/clean/events.jsonl" | tail -3
echo "== end"
