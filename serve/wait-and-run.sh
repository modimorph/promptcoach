#!/bin/bash
HERE="$(cd "$(dirname "$0")" && pwd)"; RES="$HERE/results"; mkdir -p "$RES"
DONE="$RES/lab.done"
[ -f "$DONE" ] && { echo "lab already ran ($(cat "$DONE")); delete $DONE to run again"; exit 0; }
while :; do
  now=$(date +%H%M)
  if [ "$now" -ge 2315 ]; then echo "$(date '+%F %T') time box reached, lab not run"; echo "PC down until 23:15" > "$RES/pc-status.txt"; "$HERE/lab.sh" compare >/dev/null; exit 0; fi
  if python3.13 ~/.claude/skills/cluster-engineer/scripts/health.py 2>/dev/null | grep -E '^pc +(HEALTHY|DEGRADED)' >/dev/null; then
    echo "$(date '+%F %T') PC healthy: preflight"
    if "$HERE/lab.sh" preflight; then
      echo "measured $(date '+%F %H:%M')" > "$RES/pc-status.txt"
      "$HERE/lab.sh" all
      "$HERE/lab.sh" bench
      for m in bf16 fp8 ngram; do "$HERE/lab.sh" sglang $m; done
      "$HERE/lab.sh" compare
      date '+%F %T' > "$DONE"
      echo "$(date '+%F %T') lab done"; exit 0
    fi
    echo "$(date '+%F %T') preflight or GPU gate refused; retry in 3 min"
  else
    echo "$(date '+%F %T') PC not healthy"
  fi
  sleep 180
done
