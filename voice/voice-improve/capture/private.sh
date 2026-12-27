#!/bin/bash
case "$1" in
  on)  b='{"on":true}';;
  off) b='{"on":false}';;
  status) ssh pc "curl.exe -s http://127.0.0.1:18791/health" | tr -d '\r' | python3 -c "import sys,json;d=json.load(sys.stdin);print('private',d['private'])"; exit;;
  *) echo "usage: private.sh on|off|status"; exit 2;;
esac
printf '%s' "$b" > /tmp/vi_priv.json
scp -q /tmp/vi_priv.json pc:C:/cluster/voice-improve/state/vi_priv.json || exit 1
ssh pc "curl.exe -s -X POST -H 'Content-Type: application/json' --data-binary '@C:/cluster/voice-improve/state/vi_priv.json' http://127.0.0.1:18791/private" | tr -d '\r'; echo
