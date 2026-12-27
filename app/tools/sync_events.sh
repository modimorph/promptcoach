#!/bin/bash
set -e
DRY=0
if [ "$1" = "--dry-run" ]; then DRY=1; shift; fi
SRC="${1:-$HOME/cluster/prompt-coach/data/events.jsonl}"
DST="${2:-pc:C:/cluster/prompt-coach/data/incoming/events-$(hostname -s).jsonl}"
[ -f "$SRC" ] || { echo "no events yet: $SRC"; exit 0; }
N=$(wc -l < "$SRC" | tr -d ' ')
case "$DST" in
  pc:*) CMD=(scp -q -p -o ConnectTimeout=5 "$SRC" "$DST") ;;
  *)    CMD=(cp "$SRC" "$DST") ;;
esac
if [ "$DRY" = 1 ]; then echo "dry-run: $N lines. Would run: ${CMD[*]}"; exit 0; fi
case "$DST" in pc:*) ssh -o ConnectTimeout=5 pc "echo ok" >/dev/null 2>&1 || { echo "PC unreachable (down?). Events stay local."; exit 1; } ;; esac
"${CMD[@]}"
echo "synced $N lines"
