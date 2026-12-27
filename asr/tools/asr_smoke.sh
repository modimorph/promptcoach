mkdir -p ~/coach/asr/smoke; cp /mnt/c/cluster/t1.wav ~/coach/asr/smoke/
for m in qwen3-asr-1.7b-hf musci-asr-qwen-1019-hf; do echo "== $m"; ~/asr/bin/python /mnt/c/cluster/asr_smoke.py /mnt/c/models/asr/$m ~/coach/asr/smoke/t1.wav 2>&1 | grep -v -i warn; done
echo SMOKE-DONE
