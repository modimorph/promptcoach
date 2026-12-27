#!/bin/bash
source ~/tts/bin/activate
S=/mnt/c/cluster/voice-improve/capture/staged-v4b
for v in old new; do
  R=~/vi/v4b_replay_$v; rm -rf "$R"; mkdir -p -m 700 "$R/keep"; cp -p ~/vi/capture/keep/ecapa_ref.vi ~/vi/capture/keep/ecapa_thr.json "$R/keep/"
done
cd "$S"
CUDA_VISIBLE_DEVICES="" nohup python collector_old.py --port 18796 --root ~/vi/v4b_replay_old > /tmp/v4b_old.log 2>&1 &
P1=$!
CUDA_VISIBLE_DEVICES="" nohup python collector.py --port 18795 --root ~/vi/v4b_replay_new > /tmp/v4b_new.log 2>&1 &
P2=$!
sleep 4
python - <<'PY' 2>&1 | grep -v -i "warn\|backend"
import base64, glob, io, json, pathlib, sys, time, urllib.request
import numpy as np, soundfile as sf
sys.path.insert(0, "/mnt/c/cluster/voice-improve/capture/staged-v4b")
from vi_crypto import Box, load_key
from scipy.signal import resample_poly
def load(p):
    a, sr = sf.read(p, dtype="float32", always_2d=True); a = a.mean(axis=1)
    return resample_poly(a, 16000, sr).astype(np.float32) if sr != 16000 else a
def wav(a):
    b = io.BytesIO(); sf.write(b, a, 16000, format="WAV", subtype="PCM_16"); return base64.b64encode(b.getvalue()).decode()
his, oth = [], []
for p in sorted(glob.glob("/home/user/vi/capture/keep/day0/sessions/*.flac"))[12:]:
    if p.endswith(("s-18-59-55.flac", "s-19-02-36.flac")): continue
    f = load(p)
    for off in range(0, len(f) - 96000, 96000):
        if np.sqrt(np.mean(f[off:off+96000]**2)) > 0.01: his.append(f[off:off+96000]); break
    if len(his) == 6: break
for p in sorted(glob.glob("/mnt/c/models/asr/eval/voxpopuli-cleaned-aa/audio/*.wav")):
    a = load(p)[8000:8000+96000]
    if len(a) == 96000: oth.append(a)
    if len(oth) == 6: break
print("his", len(his), "stand-in", len(oth))
def post(port, kind, rec):
    urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/ingest/{kind}", data=json.dumps(rec).encode(),
                           method="POST", headers={"Content-Type": "application/json"}), timeout=5).read()
pcm = base64.b64encode((np.ones(2400, "<i2") * 100).tobytes()).decode()
for port in (18796, 18795):
    for tag, clips in (("h", his), ("o", oth)):
        for i, a in enumerate(clips):
            u = f"v4bR-{tag}{i}"
            post(port, "rw", {"utt": u, "input": "in", "output": "out", "src": "test"})                 # early text
            post(port, "tts", {"utt": u, "rid": 1, "text": "out", "sr": 24000, "audio_b64": pcm, "src": "test"})
            post(port, "asr", {"utt": u, "text": "t", "audio_b64": wav(a), "src": "test"})              # verdict after
            post(port, "rw", {"utt": u, "input": "late", "output": "late", "src": "test"})               # late text
    for i in range(3):
        post(port, "rw", {"utt": f"v4bR-n{i}", "input": "noaudio", "output": "x", "src": "test"})       # never verified
    for i in range(2):
        post(port, "tts", {"utt": f"anon-{i}", "text": "x", "src": "test"})
def health(port): return json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/health").read())
for _ in range(90):
    if health(18795)["queue"] == 0 and health(18796)["queue"] == 0: break
    time.sleep(1)
print("held right after the stream (new):", health(18795).get("held"))
time.sleep(33)                                       # past HOLD_S = 30
box = Box(load_key())
for v, port in (("old", 18796), ("new", 18795)):
    h = health(port)
    day = pathlib.Path.home() / f"vi/v4b_replay_{v}/raw" / time.strftime("%Y-%m-%d")
    on_disk = {}
    for k in ("asr", "rw", "tts"):
        f = day / f"{k}.jsonl.vi"
        ids = [r["utt"] for r in box.read_jsonl(f)] if f.exists() else []
        on_disk[k] = sorted(ids)
    files = sorted(p.name for p in day.rglob("*.flac.vi"))
    print(f"== {v}: counts", json.dumps(dict(sorted(h["counts"].items()))), "held", h.get("held"))
    for k, ids in on_disk.items():
        print(f"   {k}: {len(ids)} records, utts {sorted(set(ids))}")
    print("   stand-in/no-audio/anon ids on disk:", [x for k in on_disk for x in on_disk[k] if not x.startswith("v4bR-h")],
          "| stand-in audio files:", [f for f in files if "v4bR-o" in f])
PY
kill $P1 $P2; sleep 1
rm -rf ~/vi/v4b_replay_old ~/vi/v4b_replay_new
echo "roots removed: $(ls -d ~/vi/v4b_replay_* 2>/dev/null | wc -l) left"
