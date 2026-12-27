#!/bin/bash
set -e; source ~/tts/bin/activate
REC=/mnt/c/cluster/ft/rec; DATA=/mnt/c/cluster/ft/data; CK=/mnt/c/cluster/ft/ckpt
ls $REC/owner_10min_norm_*.wav >/dev/null 2>&1 || { echo "no 10-min recording in $REC"; exit 2; }
H=$(date +%H%M); if [ "$H" -ge 1850 ] || [ "$H" -lt 0010 ] && [ -z "$IGNORE_RESERVED" ]; then echo "GPU reserved 19:00-23:50 (prompt-coach). Set IGNORE_RESERVED=1 only with the user's approval."; exit 3; fi
FREE=$(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits); [ "$FREE" -ge 21000 ] || { echo "free VRAM ${FREE} MiB < 21000: stop pc-llama / ComfyUI first"; exit 4; }
MD=$(python -c "from huggingface_hub import snapshot_download as s;print(s('openbmb/VoxCPM2'))")
mkdir -p $DATA $CK /mnt/c/cluster/ft/logs
python /mnt/c/cluster/ft/ft_prep.py $REC $DATA --val-blocks 1
voxcpm validate --manifest $DATA/train.jsonl
sed "s#__MODEL_DIR__#$MD#" /mnt/c/cluster/ft/vox_lora.yaml > /mnt/c/cluster/ft/vox_lora.run.yaml
cd ~/vox_ft && python scripts/train_voxcpm_finetune.py --config_path /mnt/c/cluster/ft/vox_lora.run.yaml
echo "TRAINED. Next: python /mnt/c/cluster/ft/ft_eval.py   (compares base vs LoRA by ECAPA on val + his old held-out dictation)"
