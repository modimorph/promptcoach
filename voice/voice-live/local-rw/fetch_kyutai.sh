#!/bin/bash
D=$HOME/cluster/voice-live/models/kyutai-stt-1b; mkdir -p "$D"; cd "$D" || exit 1
SRC=/C:/models/asr/kyutai-stt-1b-en_fr-mlx
ok() {
  [ "$(stat -f%z config.json 2>/dev/null)" = 1261 ] &&
  [ "$(stat -f%z tokenizer_en_fr_audio_8000.model 2>/dev/null)" = 120378 ] &&
  [ "$(stat -f%z 'mimi-pytorch-e351c8d8@125.safetensors' 2>/dev/null)" = 384644900 ] &&
  [ "$(stat -f%z model.safetensors 2>/dev/null)" = 1978423648 ]
}
for i in $(seq 1 60); do
  ok && { echo "FETCHED $(date '+%H:%M:%S')" >> fetch.log; exit 0; }
  printf 'cd %s\nlcd %s\nget config.json\nget tokenizer_en_fr_audio_8000.model\nreget "mimi-pytorch-e351c8d8@125.safetensors"\nreget model.safetensors\n' "$SRC" "$D" > /tmp/sftp_kyutai.txt
  sftp -o ControlPath=none -o ConnectTimeout=20 -o ServerAliveInterval=10 -o ServerAliveCountMax=3 -b /tmp/sftp_kyutai.txt pc >> fetch.log 2>&1
  echo "$(date '+%H:%M:%S') try $i: model $(stat -f%z model.safetensors 2>/dev/null || echo 0)/1978423648 mimi $(stat -f%z 'mimi-pytorch-e351c8d8@125.safetensors' 2>/dev/null || echo 0)/384644900" >> fetch.log
  sleep 5
done
ok
