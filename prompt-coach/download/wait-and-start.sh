#!/bin/bash
DEADLINE=$1
OUT="$(cd "$(dirname "$0")" && pwd)/wait.log"
while [ "$(date +%s)" -lt "$DEADLINE" ]; do
  if python3.13 ~/.claude/skills/cluster-engineer/scripts/health.py 2>&1 | grep -E "^pc " | grep -q "HEALTHY"; then
    echo "$(date '+%F %T') PC HEALTHY, starting" >> "$OUT"
    "$(dirname "$0")/start-on-pc.sh" >> "$OUT" 2>&1 && echo "$(date '+%F %T') start-on-pc finished rc=0" >> "$OUT" || echo "$(date '+%F %T') start-on-pc FAILED" >> "$OUT"
    exit 0
  fi
  echo "$(date '+%F %T') PC down" >> "$OUT"
  sleep 120
done
echo "$(date '+%F %T') deadline reached, PC never came up" >> "$OUT"
