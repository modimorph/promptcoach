#!/usr/bin/env python3
import json, re, sys, difflib, subprocess, pathlib
import numpy as np, soundfile as sf, webrtcvad
from scipy.signal import resample_poly
SD = pathlib.Path(sys.argv[1]); TR = sys.argv[2]
label = sys.argv[sys.argv.index("--label") + 1] if "--label" in sys.argv else SD.name
norm = lambda w: re.sub(r"[^a-z0-9']", "", w.lower())
FILL = {"um", "uh", "ah", "er", "erm", "hmm", "hm", "mm", "umm", "uhh"}
q = lambda v, p: sorted(v)[int(round(p * (len(v) - 1)))] if v else float("nan")
APPLE = pathlib.Path(__file__).parent / "swift/applestt"

def st_words(wav):
    a, sr = sf.read(wav, dtype="float32", always_2d=True); a = a[:, 0]
    a16 = resample_poly(a, 16000, sr) if sr != 16000 else a
    p = subprocess.run([str(APPLE), "st"], input=(np.clip(a16, -1, 1) * 32767).astype("<i2").tobytes(), capture_output=True)
    out = []
    for l in p.stdout.decode().splitlines():
        d = json.loads(l)
        if d.get("final"):
            for w, s, e in d["words"]:
                for x in w.split():
                    if norm(x): out.append((norm(x), s, e))
    return out

L = [json.loads(l) for l in open(TR)]
truth = [(norm(x), s, e) for d in L[1:] if d.get("final") for w, s, e in d["words"] for x in w.split() if norm(x)]
tj = json.loads((SD / "transcript.json").read_text())
ph = [p for p in tj["phrases"] if p.get("tts_start_s") is not None]
seq, owner = [], []
for i, p in enumerate(ph):
    for w in p["raw"].split():
        if norm(w): seq.append(norm(w)); owner.append(i)
sm = difflib.SequenceMatcher(None, [w for w, _, _ in truth], seq, autojunk=False)
first, last = {}, {}
for a, b, n in sm.get_matching_blocks():
    for k in range(n):
        i = owner[b + k]; e = truth[a + k][2]
        first.setdefault(i, e); last[i] = e
lf, ll, drift = [], [], []
for i, p in enumerate(ph):
    if i in first:
        lf.append((p["tts_start_s"] - first[i]) * 1e3); ll.append((p["tts_start_s"] - last[i]) * 1e3)
        drift.append((first[i], lf[-1]))
tts, sr = sf.read(SD / "tts.wav", dtype="float32", always_2d=True); tts = tts[:, 0]
n = len(tts) // 480
rms = np.sqrt((tts[:n * 480].reshape(n, 480) ** 2).mean(1)); on = rms > 0.006
idx = np.nonzero(on)[0]
gaps = []
if len(idx):
    run = 0
    for j in range(idx[0], idx[-1] + 1):
        if not on[j]: run += 1
        else:
            if run * 0.01 > 0.4: gaps.append(((j - run) * 0.01, j * 0.01))
            run = 0
mic, msr = sf.read(SD / "mic.wav", dtype="float32", always_2d=True); mic = mic[:, 0]
m16 = resample_poly(mic, 1, 3).astype(np.float32)
vad = webrtcvad.Vad(2); vv = []
for j in range(0, len(m16) - 480, 480):
    vv.append(vad.is_speech((m16[j:j + 480] * 32767).astype(np.int16).tobytes(), 16000))
vv = np.array(vv)
def input_pause(a, b):
    ia, ib = max(0, int(a / 0.03)), min(len(vv), int(b / 0.03) + 1)
    r = best = 0
    for v in vv[ia:ib]:
        r = 0 if v else r + 1; best = max(best, r)
    return best * 0.03 >= 0.4
starts = [p["tts_start_s"] for p in ph]
talk_gaps = []
for a, b in gaps:
    nxt = [k for k, s in enumerate(starts) if s >= b - 0.02]
    Lg = lf[min(nxt[0], len(lf) - 1)] / 1e3 if nxt and lf else 1.0
    if not input_pause(a - Lg - 0.3, b - Lg + 0.3): talk_gaps.append((round(a, 2), round(b - a, 2)))
def st_seg(a, b):
    seg = tts[int(a * sr):int(b * sr)]
    if len(seg) < sr // 10: return []
    tmp = SD / "_seg.wav"; sf.write(tmp, seg, sr); w = st_words(tmp); tmp.unlink(); return w
fin = [(w, e) for w, s, e in truth if w in FILL]
fl, fout, fexp, invented = [], 0, 0, 0
fq = list(fin)
for p in ph:
    nf = sum(1 for x in (p.get("spoken") or "").split() if norm(x) in FILL)
    if not nf: continue
    fexp += nf
    got = [x for x in st_seg(p["tts_start_s"], p.get("tts_end_s") or p["tts_start_s"] + 3) if x[0] in FILL]
    fout += min(nf, len(got))
    for g in got[:nf]:
        t_out = p["tts_start_s"] + g[2]
        cand = [f for f in fq if f[1] <= t_out]
        if cand:
            f = cand[-1]; fq.remove(f); fl.append((t_out - f[1]) * 1e3)
nin_f = len(fin)
spoken_f = sum(1 for p in tj["phrases"] for x in (p.get("spoken") or "").split() if norm(x) in FILL)
dur_in = len(mic) / msr; span = (idx[-1] - idx[0]) * 0.01 if len(idx) else 0
third = len(drift) // 3
res = {"label": label, "chunks": len(ph), "lag_first_p50": round(q(lf, .5)), "lag_first_p90": round(q(lf, .9)), "lag_first_max": round(max(lf)),
       "lag_last_p50": round(q(ll, .5)),
       "drift_first_third_p50": round(q([x for _, x in drift[:third]], .5)), "drift_last_third_p50": round(q([x for _, x in drift[-third:]], .5)),
       "gaps_gt400": len(gaps), "gaps_while_talking": len(talk_gaps), "talk_gaps": talk_gaps[:8],
       "fillers_in_asr": nin_f, "fillers_in_text_spoken": spoken_f, "fillers_heard_in_tts": fout, "fillers_matched": len(fl), "filler_lag_p50": round(q(fl, .5)) if fl else None,
       "out_speech_span_s": round(span, 1), "input_s": round(dur_in, 1),
       "fallbacks": sum(1 for p in tj["phrases"] if p.get("fallback")), "items": len(tj["phrases"])}
print(json.dumps(res))
(SD / "measure.json").write_text(json.dumps(res, indent=1))
