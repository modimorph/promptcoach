cd /mnt/c/cluster/voice-improve/capture/tests
VI_PCDIR=/mnt/c/cluster/voice-live/staged-v4 ~/tts/bin/python test_v4_live_flag.py 2>&1 | grep -E "PASS|FAIL"
