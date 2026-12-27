#!/bin/bash
mkdir -p /mnt/c/cluster/voice-improve/logs
python3 /mnt/c/cluster/voice-improve/capture/purge.py >> /mnt/c/cluster/voice-improve/logs/purge.log 2>&1
