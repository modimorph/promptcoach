pkill -f "snapshot_download" 
source ~/oute/bin/activate
pip install -q hf_transfer 2>&1 | tail -1
export HF_HUB_ENABLE_HF_TRANSFER=1 HF_HUB_DOWNLOAD_TIMEOUT=60
date
python - <<'PY'
from huggingface_hub import snapshot_download
print(snapshot_download("OuteAI/OuteTTS-1.0-0.6B",max_workers=8))
print(snapshot_download("ibm-research/DAC.speech.v1.0",max_workers=8,allow_patterns=["*1.5kbps*","*.json"]))
PY
date
