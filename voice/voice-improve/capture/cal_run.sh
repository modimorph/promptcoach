cd /mnt/c/cluster/voice-improve/capture
CUDA_VISIBLE_DEVICES="" ~/tts/bin/python calibrate.py 2>&1 | grep -v -i "warn\|available_backends\|torchaudio" | tail -5
