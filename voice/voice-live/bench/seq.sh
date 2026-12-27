if pgrep -f qwen_one.py >/dev/null; then echo "qwen_one still running"; exit 1; fi
cp /mnt/c/cluster/qwen_sample.wav /mnt/c/cluster/qwen_sample_run1.wav
echo "== QWEN"; ~/tts/bin/python /mnt/c/cluster/qwen_one.py 2>&1 | grep -E "^QWEN|Error|Traceback"
echo "== DSM"; ~/tts/bin/python /mnt/c/cluster/dsm_one.py 2>&1 | grep -E "^DSM|Error|Traceback"
echo "== ECAPA"; ~/tts/bin/python /mnt/c/cluster/ecapa.py /mnt/c/cluster/qwen_sample.wav /mnt/c/cluster/dsm_sample.wav 2>&1 | grep -E "ECAPA|Error"
echo DONE
