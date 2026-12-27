export COACH_OVERLAY=/mnt/c/cluster/prompt-coach/lab/config.pc.toml:$HOME/coach/vram.toml PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True COACH_ADAPTER_DIR=$HOME/coach/adapters HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1
source $HOME/ft/bin/activate; cd /mnt/c/cluster/prompt-coach/lab
LOG=/mnt/c/cluster/prompt-coach/logs/nightly-manual2-2026-11-22.log
echo "== $(date '+%F %T %z') resume (train, batch 2 x accum 8), no window stop, guard bypass" >>$LOG
PYTHONPATH=. setsid nohup python $HOME/coach/run_now.py >>$LOG 2>&1 < /dev/null &
echo $! > $HOME/coach/run_now2.pid; echo PID $!
