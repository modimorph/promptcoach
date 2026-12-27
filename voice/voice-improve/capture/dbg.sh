cd /mnt/c/cluster/voice-improve/capture
CUDA_VISIBLE_DEVICES="" ~/tts/bin/python - <<'PY' 2>&1 | grep -v -i "warn\|backend"
import sys, glob, io, pathlib, numpy as np, soundfile as sf
sys.path.insert(0, ".")
from collector import Filter
from vi_crypto import Box
box = Box(); f = Filter(box, pathlib.Path.home()/"vi/capture")
print("thr", f.thr, "err", f.err)
sess = sorted(glob.glob("/home/user/vi/capture/keep/day0/sessions/*.flac"))
for p in sess[12:16]:
    full, sr = sf.read(p, dtype="float32", always_2d=True); full = full.mean(axis=1)
    print(pathlib.Path(p).name, len(full)/sr, sr)
    sc = []
    for off in range(0, len(full)-96000, 96000)[:8]:
        a = full[off:off+96000]; sc.append((round(float(np.sqrt(np.mean(a**2))),3), round(f.score(a),2)))
    print(sc)
PY
