source ~/tts/bin/activate
cd /mnt/c/cluster/voice-live/staged-v4
nohup python vl_tts_server.py --host 127.0.0.1 --port 18198 --device cpu --threads 4 --keepwarm-s 0 \
  --weights /mnt/c/models/pocket/english --voice /mnt/c/cluster/voice-live/voice/owner_pocket_long.safetensors > /tmp/stage_tts.log 2>&1 &
echo $! > /tmp/stage_tts.pid
for i in $(seq 1 60); do curl -s -m 2 http://127.0.0.1:18198/health >/dev/null && break; sleep 2; done
curl -s http://127.0.0.1:18198/health; echo
tail -3 /tmp/stage_tts.log
