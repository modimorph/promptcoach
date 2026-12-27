cd /mnt/c/cluster/voice-improve/capture/tests
~/tts/bin/python -m pytest -q -p no:cacheprovider test_v4_capture.py test_v4_review.py 2>&1 | tail -3
VI_PCDIR=/mnt/c/cluster/voice-live/staged-v4 ~/tts/bin/python test_v4_live_flag.py 2>&1 | grep -E "PASS|FAIL"
