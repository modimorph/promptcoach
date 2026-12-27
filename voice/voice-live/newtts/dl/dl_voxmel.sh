set -x
mkdir -p ~/newtts/voxmel; cd ~/newtts/voxmel
~/tts/bin/python - <<'P'
from huggingface_hub import snapshot_download
for r in "VoxDance-Lab/VoxMel-0.3B,charactr/vocos-mel-24khz".split(","):
    p=snapshot_download(r,local_dir="/home/user/newtts/voxmel/"+r.split("/")[1]); print("DONE",r,p,flush=True)
P
git clone --depth 1 https://github.com/VoxDance-Lab/VoxMel.git
du -sh ~/newtts/voxmel; echo ALLDONE
