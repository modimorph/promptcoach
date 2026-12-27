#!/bin/bash
D=$HOME/cluster/models/mlx/Qwen3.5-4B-MLX-4bit; cd $D
for i in $(seq 1 60); do
  printf 'cd /C:/models/mlx/Qwen3.5-4B-MLX-4bit\nlcd %s\nmget *.json\nmget *.jinja\nreget model.safetensors\n' "$D" > /tmp/sftp_b.txt
  sftp -o ControlPath=none -o ConnectTimeout=20 -o ServerAliveInterval=10 -o ServerAliveCountMax=3 -b /tmp/sftp_b.txt pc >> fetch.log 2>&1
  [ "$(stat -f%z model.safetensors 2>/dev/null)" = 3034300695 ] && { echo FETCHED >> fetch.log; exit 0; }
  sleep 5
done
