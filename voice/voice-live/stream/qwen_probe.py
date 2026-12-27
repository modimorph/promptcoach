#!/usr/bin/env python3
import json, sys, time, pathlib, threading
import numpy as np, webrtcvad
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "live"))
from live import STT
raw, out = sys.argv[1], sys.argv[2]
STEP = float(sys.argv[3]) if len(sys.argv) > 3 else 0.5
a = np.frombuffer(open(raw, "rb").read(), np.int16).astype(np.float32) / 32768
stt = STT(); stt.transcribe(np.zeros(8000, np.float32))
vad = webrtcvad.Vad(2)
lines = []; t0 = time.time() + 0.05
seg0 = 0; sil = 0; voiced = False; last_call = 0
i = 0; F = 480
while i + F <= len(a):
    d = t0 + i / 16000 - time.time()
    if d > 0: time.sleep(d)
    fr = a[i:i + F]; i += F
    v = vad.is_speech((fr * 32767).astype(np.int16).tobytes(), 16000)
    sil = 0 if v else sil + 1
    voiced = voiced or v
    pos = i / 16000
    if voiced and sil >= 10 and pos - seg0 > 0.5:
        txt = stt.transcribe(a[int(seg0 * 16000):i])
        lines.append({"t": time.time(), "final": True, "a0": seg0, "a1": pos, "text": txt, "words": []})
        seg0 = pos; voiced = False; last_call = time.time()
    elif voiced and time.time() - last_call >= STEP:
        txt = stt.transcribe(a[int(seg0 * 16000):i])
        last_call = time.time()
        lines.append({"t": time.time(), "final": False, "a0": seg0, "a1": pos, "text": txt, "words": []})
    elif not voiced and sil > 10:
        seg0 = pos
with open(out, "w") as f:
    f.write(json.dumps({"t0": t0}) + "\n")
    for d in lines: f.write(json.dumps(d) + "\n")
print("calls", len(lines), "finals", sum(d["final"] for d in lines))
print(" ".join(d["text"] for d in lines if d["final"]))
