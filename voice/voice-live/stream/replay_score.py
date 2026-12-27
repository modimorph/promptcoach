#!/usr/bin/env python3
import sys, json, re, pathlib, http.client
import numpy as np, soundfile as sf, webrtcvad
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from scipy.signal import resample_poly
D = pathlib.Path(sys.argv[1]); label = sys.argv[sys.argv.index("--label") + 1] if "--label" in sys.argv else D.name
norm = lambda w: re.sub(r"[^a-z0-9']", "", w.lower())
FILL = {"um", "uh", "ah", "er", "erm", "hmm", "hm", "mm", "umm", "uhh", "hmmm"}
tj = json.loads((D / "transcript.json").read_text()); P = tj["phrases"]
words = [len([w for w in (p.get("raw") or "").split() if norm(w) and norm(w) not in FILL]) for p in P]
fb = [p.get("fallback", "") for p in P]
changed = sum(1 for p in P if not p.get("fallback") and norm(p.get("spoken", "")) != norm(p.get("raw", "")))
mic, sr = sf.read(D / "mic.wav", dtype="float32", always_2d=True); mic = mic[:, 0]
tts, _ = sf.read(D / "tts.wav", dtype="float32", always_2d=True); tts = tts[:, 0]
m16 = resample_poly(mic, 1, 3).astype(np.float32); vad = webrtcvad.Vad(2)
vv = np.array([vad.is_speech((np.clip(m16[j:j + 480], -1, 1) * 32767).astype(np.int16).tobytes(), 16000) for j in range(0, len(m16) - 480, 480)])
n = len(tts) // 480; on = np.sqrt((tts[:n * 480].reshape(n, 480) ** 2).mean(1)) > 0.006
idx = np.nonzero(on)[0]; gaps = []
if len(idx):
    run = 0
    for j in range(idx[0], idx[-1] + 1):
        if not on[j]: run += 1
        else:
            if run * 0.01 > 0.5: gaps.append(((j - run) * 0.01, run * 0.01))
            run = 0
starts = [(p["tts_start_s"], p["start_s"], p["end_s"]) for p in P if p.get("tts_start_s") is not None]
mid = 0
for a, d in gaps:
    nxt = [s for s in starts if s[0] >= a + d - 0.02]
    if not nxt: continue
    s0 = nxt[0][1]
    ia, ib = max(0, int((s0 - 1.5) / 0.03)), max(0, int(s0 / 0.03))
    r = best = 0
    for v in vv[ia:ib]:
        r = 0 if v else r + 1; best = max(best, r)
    if best * 0.03 < 0.4: mid += 1
sp = [p.get("speed") for p in P if p.get("speed")]
judge = []
if "--no-judge" not in sys.argv:
    src_ = open(pathlib.Path(__file__).parent / "score.py").read()
    J = src_[src_.index('JUDGE = """') + 11:src_.index('"""', src_.index('JUDGE = """') + 11)]
    for p in P:
        src = " ".join(w for w in (p.get("raw") or "").split() if norm(w) not in FILL)
        if len(src.split()) < 3 or not p.get("spoken"): continue
        body = {"model": "coach", "temperature": 0, "max_tokens": 60, "stream": False, "chat_template_kwargs": {"enable_thinking": False},
                "messages": [{"role": "system", "content": J}, {"role": "user", "content": f"SOURCE: {src}\nOUTPUT: {p['spoken']}"}]}
        g = None
        try:
            c = http.client.HTTPConnection("100.100.0.10", 8085, timeout=15)
            c.request("POST", "/v1/chat/completions", json.dumps(body), {"Content-Type": "application/json"})
            t = json.loads(c.getresponse().read())["choices"][0]["message"]["content"]; g = json.loads(t[t.index("{"):t.rindex("}") + 1])
        except Exception:
            pass
        if g: judge.append((p.get("fallback", ""), g))
b2 = [1 for f, g in judge if str(g.get("level")).upper() in ("B2", "C1", "C2") and g.get("upgraded") and g.get("meaning_kept") and not g.get("invented")]
rw = [g for f, g in judge if not f]
mok = [1 for g in rw if g.get("meaning_kept") and not g.get("invented")]
_vfirst = next((k * 0.03 for k, v in enumerate(vv) if v), None)
_first_out = min([p["tts_start_s"] for p in P if p.get("tts_start_s") is not None], default=None)
start_lat_s = round(_first_out - _vfirst, 2) if (_vfirst is not None and _first_out is not None) else None
lags = [round(p["tts_start_s"] - p["start_s"], 2) for p in P if p.get("tts_start_s") is not None and p.get("start_s") is not None]
from rubric import grade as _rgrade
_rg = []
for _p in (P if "P" in dir() and isinstance(P, list) else ph):
    _src = " ".join(w for w in (_p.get("raw") or "").split() if norm(w) not in FILL)
    if len(_src.split()) >= 3 and _p.get("spoken"):
        _rg.append(_rgrade(_src, _p["spoken"]))
b2_rubric = round(sum(1 for g in _rg if g["b2plus"]) / max(1, len(_rg)), 2)
res = {"label": label, "start_lat_s": start_lat_s, "lag_p50_s": sorted(lags)[len(lags) // 2] if lags else None, "lag_max_s": max(lags) if lags else None, "lag_last_s": lags[-1] if lags else None, "b2plus_rubric": b2_rubric, "rubric_n": len(_rg), "chunks": len(P), "words_per_chunk_median": sorted(words)[len(words) // 2] if words else 0,
       "chunks_1_2_words": sum(1 for w in words if w <= 2), "changed": changed, "start_raw": sum(1 for f in fb if f == "start"),
       "guard": sum(1 for f in fb if f.startswith("guard")), "timeouts": sum(1 for f in fb if "rewrite_error" in f),
       "b2plus": round(len(b2) / max(1, len(judge)), 2), "graded": len(judge), "meaning_ok": round(len(mok) / max(1, len(rw)), 2),
       "gaps_over_500": len(gaps), "mid_speech_gaps_over_500": mid, "slowed_chunks": sum(1 for x in sp if x < 0.99), "speed_n": len(sp),
       "seconds": round(len(mic) / sr, 1)}
print(json.dumps(res))
