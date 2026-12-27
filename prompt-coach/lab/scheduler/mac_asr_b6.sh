#!/bin/bash
set -u
ROOT="$HOME/cluster/prompt-coach"
ASR="$ROOT/asr"
exec >>"$ROOT/logs/asr-b6-pull-$(date +%F).log" 2>&1
echo "== $(date '+%F %T %z') b6 pull check"
[ -f "$ASR/runs/b6-pc/b6-report.json" ] && { echo "already done"; exit 0; }
pgrep -f "asrlab.b6_mac" >/dev/null && { echo "Mac half running"; exit 0; }
mkdir "/tmp/asr-b6-pull.lock" 2>/dev/null || { echo "another pull is copying"; exit 0; }
trap 'rmdir /tmp/asr-b6-pull.lock' EXIT
ssh -o ConnectTimeout=10 pc "echo ok" >/dev/null 2>&1 || { echo "PC unreachable"; exit 2; }
if [ ! -f "$ASR/runs/b6-pc/b6-report.json" ] && ssh pc "Test-Path C:\cluster\prompt-coach\asr\runs\b6\B6_PC_DONE" 2>/dev/null | grep -q True; then
  mkdir -p "$ASR/runs/b6-pc"
  P=pc:C:/cluster/prompt-coach/asr/runs/b6
  mkdir -p "$ASR/runs/b6-pc/adapter" && \
  scp -q "$P/canary/adapter-bf16/adapter_model.safetensors" "$P/canary/adapter-bf16/adapter_config.json" "$ASR/runs/b6-pc/adapter/" && \
  scp -q "$P/sketch-hf-base.json" "$P/sketch-hf-adapter.json" "$P/pc-base.json" "$P/pc-adapter.json" "$P/pc-adapter-opus.json" \
         "$P/canary/train.json" "$ASR/runs/b6-pc/" && \
  scp -q -r "pc:C:/cluster/prompt-coach/asr/runs/b6/eval-opus" "$ASR/runs/b6-pc/" && \
  (cd "$ASR" && nohup "$HOME/.local/share/uv/tools/mlx-audio/bin/python" -m asrlab.b6_mac "$ASR/runs/b6-pc" \
     >"$ROOT/logs/asr-b6-mac-$(date +%F).log" 2>&1 &) && echo "B6 Mac half started" || echo "B6 pull failed"
fi
echo "== $(date '+%F %T %z') b6 pull end"
