#!/bin/sh
while true; do
  curl -s -m 5 http://127.0.0.1:8796/v1/chat/completions -H 'Content-Type: application/json' \
   -d '{"max_tokens":1,"messages":[{"role":"user","content":"ok"}]}' >/dev/null 2>&1
  sleep 20
done
