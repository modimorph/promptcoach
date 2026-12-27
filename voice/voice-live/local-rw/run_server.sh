#!/bin/sh
M=${MODEL:-$HOME/cluster/models/mlx/local-rw-current}
export HF_HUB_OFFLINE=1
exec $HOME/.local/share/uv/tools/mlx-lm/bin/python -m mlx_lm server --model "$M" --host 127.0.0.1 --port 8796 \
  --chat-template-args '{"enable_thinking": false}' --prompt-cache-size 8 --max-tokens 64 --temp 0.1
