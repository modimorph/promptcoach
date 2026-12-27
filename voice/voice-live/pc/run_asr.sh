#!/bin/bash
source ~/asr/bin/activate
cd /mnt/c/cluster/voice-live
while true; do
  echo "$(date '+%F %T') start" >> logs/asr_server.log
  python asr_server.py --host 127.0.0.1 --port 18790 >> logs/asr_server.log 2>&1
  echo "$(date '+%F %T') exit $?" >> logs/asr_server.log
  sleep 3
done
