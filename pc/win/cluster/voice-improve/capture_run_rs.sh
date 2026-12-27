pkill -f "capture/collector.py"; sleep 8
curl -s http://127.0.0.1:18791/health
echo; grep -c dropped_unverified /mnt/c/cluster/voice-improve/capture/collector.py
