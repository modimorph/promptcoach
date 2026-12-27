pgrep -af "voice-improve/capture/collector.py" | cut -c1-120
pkill -f "python /mnt/c/cluster/voice-improve/capture/collector.py"
sleep 25
pgrep -af "voice-improve/capture/collector.py" | cut -c1-120
curl -s -m 3 http://127.0.0.1:18791/health; echo
tail -3 /mnt/c/cluster/voice-improve/logs/capture.log
