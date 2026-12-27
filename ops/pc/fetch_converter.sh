#!/bin/bash
set -eu
SHA=5aeac37a35b44fde4bdffaec9159f2fcb253b622
D=$HOME/coach/llama.cpp-src
if [ -f "$D/convert_lora_to_gguf.py" ] && [ -f "$D/conversion/qwen.py" ]; then echo "CONVERTER=$D (cached)"; exit 0; fi
rm -rf "$D"; mkdir -p "$D"; cd "$D"
git init -q
git remote add origin https://github.com/ggml-org/llama.cpp
git sparse-checkout init --no-cone
git sparse-checkout set --no-cone '/convert_hf_to_gguf.py' '/convert_lora_to_gguf.py' '/conversion/' '/gguf-py/'
git fetch -q --depth 1 --filter=blob:none origin "$SHA"
git checkout -q FETCH_HEAD
grep -q "Qwen3_5ForConditionalGeneration" conversion/qwen.py || { echo "CONVERTER_ERROR qwen35 class missing"; exit 6; }
echo "CONVERTER=$D"
