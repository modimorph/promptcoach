date; ps -o pid,etime,stat,pcpu -p 378
ls -la ~/.cache/huggingface/hub/models--Qwen--Qwen3-TTS-12Hz-0.6B-Base/blobs/ | tail -3
ls -la /mnt/c/cluster/qwen_sample.wav 2>&1
nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader
