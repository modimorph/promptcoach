#!/bin/bash
set -u
ROOT="$HOME/cluster/prompt-coach"
ASR="$ROOT/asr"
PCASR="C:/cluster/prompt-coach/asr"
mkdir -p "$ASR/reports" "$ASR/vocab" "$ROOT/logs"
exec >>"$ROOT/logs/asr-pull-$(date +%F).log" 2>&1
echo "== $(date '+%F %T %z') asr pull start"
if ! ssh -o ConnectTimeout=10 pc "echo ok" >/dev/null 2>&1; then
  echo "PC unreachable: no pull"; exit 2
fi
scp -q "pc:$PCASR/reports/latest.json" "$ASR/reports/latest.json" || echo "no latest.json on the PC"
D=$(/usr/bin/python3 -c "import json,sys; print(json.load(open('$ASR/reports/latest.json')).get('date',''))" 2>/dev/null)
if [ -n "$D" ] && printf '%s' "$D" | grep -Eq '^[0-9]{4}-[0-9]{2}-[0-9]{2}$'; then
  scp -q "pc:$PCASR/reports/$D.json" "$ASR/reports/$D.json" || echo "no dated report $D.json on the PC"
fi
scp -q "pc:$PCASR/vocab/current.json" "$ASR/vocab/current.json.new" 2>/dev/null && mv "$ASR/vocab/current.json.new" "$ASR/vocab/current.json" || echo "no vocab/current.json on the PC"
mkdir -p "$ROOT/data/asr/spans"
scp -q "pc:C:/cluster/prompt-coach/data/asr/spans/latest.jsonl" "$ROOT/data/asr/spans/latest.jsonl" 2>/dev/null || echo "no spans on the PC"
(cd "$ASR" && "$ROOT/.venv/bin/python" -m asrlab.report) || echo "asrlab.report rc=$?"
if [ -f "$ASR/swap.py" ]; then
  python3 "$ASR/swap.py" nightly || echo "swap.py nightly rc=$?"
else
  echo "no swap.py yet"
fi
echo "== $(date '+%F %T %z') asr pull end"
