ps aux | grep -Ei 'python|tts|qwen|moshi|kyutai|curl|wget' | grep -v grep | head
echo --- ; ls -la ~ | head -40
echo --- ; find ~ -maxdepth 3 \( -name '*.wav' -o -name '*.log' -o -name '*.py' -o -name '*.sh' \) -mmin -400 2>/dev/null | grep -v -E 'site-packages|\.cache/pip|\.local' | head -30
echo --- ; du -sh ~/.cache/huggingface 2>/dev/null; find ~/.cache/huggingface -name '*.incomplete' 2>/dev/null; ls ~/.cache/huggingface/hub 2>/dev/null
nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv
