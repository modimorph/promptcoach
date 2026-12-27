#!/bin/bash
source ~/tts/bin/activate
cd /mnt/c/cluster/voice-live
while true; do
  echo "$(date '+%F %T') start" >> logs/tts_server.log
  python vl_tts_server.py --host 127.0.0.1 --port 18098 --device cpu --threads 4 --keepwarm-s 60 \
    --weights /mnt/c/models/pocket/english --voice /mnt/c/cluster/voice-live/voice/owner_pocket_long.safetensors \
    >> logs/tts_server.log 2>&1
  echo "$(date '+%F %T') exit $?" >> logs/tts_server.log
  sleep 3
done
