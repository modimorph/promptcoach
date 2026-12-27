#!/bin/bash
source ~/tts/bin/activate
mkdir -p /mnt/c/cluster/voice-improve/logs
while true; do
  echo "$(date '+%F %T') start" >> /mnt/c/cluster/voice-improve/logs/capture.log
  CUDA_VISIBLE_DEVICES="" python /mnt/c/cluster/voice-improve/capture/collector.py >> /mnt/c/cluster/voice-improve/logs/capture.log 2>&1
  echo "$(date '+%F %T') exit $?" >> /mnt/c/cluster/voice-improve/logs/capture.log
  sleep 3
done
