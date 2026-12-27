set -x
mkdir -p ~/newtts/audio8; cd ~/newtts/audio8
~/tts/bin/python - <<'P'
from huggingface_hub import snapshot_download
for r in "Edge0/Audio8-TTS-Preview-0.1b".split(","):
    p=snapshot_download(r,local_dir="/home/user/newtts/audio8/"+r.split("/")[1]); print("DONE",r,p,flush=True)
P
git clone --depth 1 https://github.com/Audio8-AI/Audio8_TTS.git
du -sh ~/newtts/audio8; echo ALLDONE
