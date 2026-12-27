#!/bin/bash
set -u
ROOT="$HOME/cluster/prompt-coach"
mkdir -p "$ROOT/reports" "$ROOT/state" "$ROOT/logs"
exec >>"$ROOT/logs/mac-report-$(date +%F).log" 2>&1
if ssh -o ConnectTimeout=10 pc "echo ok" >/dev/null 2>&1; then
  scp -q -r "pc:C:/cluster/prompt-coach/state/reports/*" "$ROOT/reports/" 2>/dev/null
  rm -rf "$ROOT/data/labels-pc"; mkdir -p "$ROOT/data/labels-pc" "$ROOT/data/labels"
  scp -q -r "pc:C:/cluster/prompt-coach/data/labels/*" "$ROOT/data/labels-pc/" 2>/dev/null
  for d in "$ROOT"/data/labels-pc/*/; do [ -d "$d" ] || continue; n=$(basename "$d"); [ -e "$ROOT/data/labels/$n" ] || cp -R "$d" "$ROOT/data/labels/$n"; done
  scp -q "pc:C:/cluster/prompt-coach/state/promote-ledger.jsonl" "pc:C:/cluster/prompt-coach/state/champion.json" "$ROOT/state/" 2>/dev/null
fi
if ! ssh -o ConnectTimeout=10 pc "echo ok" >/dev/null 2>&1; then echo "$(date '+%F %T %z') PC off at report time: last night's nightly run was skipped or not reachable" >>"$ROOT/logs/skipped-nights.log"; fi
LATEST=$(ls -t "$ROOT"/reports/*.md 2>/dev/null | head -1)
if [ -n "$LATEST" ]; then
  MSG=$(grep -m1 -E '^- Decision:' "$LATEST" | sed 's/[`*"]//g' | cut -c1-120)
  REM=$(grep -m1 -E '^## Open reminders' "$LATEST" | sed 's/## //')
  osascript -e "display notification \"$MSG\" with title \"Prompt Coach\" subtitle \"$REM\""
else
  osascript -e 'display notification "No report from the PC (down or not run)" with title "Prompt Coach"'
fi
