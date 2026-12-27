cd /mnt/c/cluster/voice-improve/capture
~/tts/bin/python - <<'PY' 2>&1 | grep -v -i "warn\|backend"
import io, json, sys, time, glob, pathlib, urllib.request
import numpy as np, soundfile as sf
sys.path.insert(0, ".")
from vi_client import CAP
def seg(path, off=0, n=6):
    a, sr = sf.read(path, dtype="float32", always_2d=True); a = a.mean(axis=1)
    if sr != 16000:
        from scipy.signal import resample_poly; a = resample_poly(a, 16000, sr).astype(np.float32)
    return a[int(off*16000):int((off+n)*16000)]
def wav(a):
    b = io.BytesIO(); sf.write(b, a, 16000, format="WAV", subtype="PCM_16"); return b.getvalue()
sess = sorted(glob.glob("/home/user/vi/capture/keep/day0/sessions/*.flac"))
vox = sorted(glob.glob("/mnt/c/models/asr/eval/voxpopuli-cleaned-aa/audio/*.wav"))
his, oth = [], []
for p in sess[12:]:
    if p.endswith(("s-18-59-55.flac", "s-19-02-36.flac")): continue
    full, sr0 = sf.read(p, dtype="float32", always_2d=True); full = full.mean(axis=1)
    if sr0 != 16000:
        from scipy.signal import resample_poly; full = resample_poly(full, 16000, sr0).astype(np.float32)
    for off in range(0, len(full) - 96000, 96000):
        a = full[off:off+96000]
        if np.sqrt(np.mean(a**2)) > 0.01: his.append(a); break
    if len(his) == 10: break
for p in vox:
    a = seg(p, 0.5)
    if len(a) == 96000: oth.append(a)
    if len(oth) == 10: break
print("his", len(his), "standin", len(oth))
for i, a in enumerate(his):
    CAP.audio("asr", f"v4tC-h{i}", wav(a), text="t", src="test"); CAP.event("rw", f"v4tC-h{i}", input="a", output="b", src="test")
for i, a in enumerate(oth):
    CAP.audio("asr", f"v4tC-o{i}", wav(a), text="t", src="test"); CAP.event("rw", f"v4tC-o{i}", input="a", output="b", src="test")
time.sleep(1)
for _ in range(60):
    h = json.loads(urllib.request.urlopen("http://127.0.0.1:18791/health").read())
    if h["queue"] == 0: break
    time.sleep(1)
time.sleep(1)
print(json.dumps(json.loads(urllib.request.urlopen("http://127.0.0.1:18791/health").read())["counts"]))
raw = pathlib.Path.home()/"vi/capture/raw"
kept_o = [p.name for p in raw.rglob("*") if p.is_file() and "v4tC-o" in p.name]
print("stand-in files on disk:", len(kept_o))
PY
