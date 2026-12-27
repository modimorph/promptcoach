set -x
mkdir -p ~/newtts/tontaube; cd ~/newtts/tontaube
~/tts/bin/python - <<'P'
from huggingface_hub import snapshot_download
for r in "TontaubeAI/TontaubeV1.1-int4".split(","):
    p=snapshot_download(r,local_dir="/home/user/newtts/tontaube/"+r.split("/")[1]); print("DONE",r,p,flush=True)
P
git clone --branch v1.1.0 --depth 1 https://github.com/craitech/tontaube.git
du -sh ~/newtts/tontaube; echo ALLDONE
