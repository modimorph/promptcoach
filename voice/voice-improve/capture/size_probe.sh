cd /mnt/c/cluster/voice-improve/capture
CUDA_VISIBLE_DEVICES="" ~/tts/bin/python - <<'PY' 2>&1 | grep -v -i "warn\|backend"
import glob, io, numpy as np, soundfile as sf, sys
sys.path.insert(0, ".")
from vi_crypto import Box
from scipy.signal import resample_poly
b = Box(); tot_s = 0; tot_b = 0
for p in sorted(glob.glob("/home/user/vi/capture/keep/day0/sessions/*.flac"))[:8]:
    a, sr = sf.read(p, dtype="float32", always_2d=True); a = a.mean(axis=1)
    a = resample_poly(a, 2, 3).astype(np.float32) if sr == 24000 else a
    for off in range(0, len(a) - 96000, 96000):
        w = a[off:off+96000]
        if np.sqrt(np.mean(w**2)) > 0.01:
            buf = io.BytesIO(); sf.write(buf, w, 16000, format="FLAC", subtype="PCM_16")
            tot_b += len(b.seal(buf.getvalue())); tot_s += 6
print("voiced windows", tot_s//6, "sealed bytes per speech minute", round(tot_b / tot_s * 60))
PY
