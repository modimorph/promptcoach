#!/bin/bash
D=${1:-$(date +%F)}
~/cluster/voice-improve/capture/push_signals.sh
cat > /tmp/vi_join_run.sh <<X
cd /mnt/c/cluster/voice-improve/capture
~/tts/bin/python join.py --date $D --stats 2>&1 | grep -v -i "warn\|backend"
du -sb ~/vi/capture/raw/$D | cut -f1 | xargs -I{} echo "raw bytes for $D: {}"
cat ~/vi/capture/raw/$D/counts.json 2>/dev/null; echo
X
~/cluster/voice-improve/capture/pcwsl.sh /tmp/vi_join_run.sh
