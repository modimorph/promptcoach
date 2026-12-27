#!/usr/bin/env python3
import argparse, datetime, difflib, http.client, json, pathlib, re, subprocess, sys
import numpy as np, soundfile as sf, webrtcvad
from scipy.signal import resample_poly

HOME = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "live")); sys.path.insert(0, str(HOME / "stream"))
ap = argparse.ArgumentParser()
ap.add_argument("run"); ap.add_argument("inp"); ap.add_argument("truth")
ap.add_argument("--label", default=""); ap.add_argument("--args", default=""); ap.add_argument("--no-judge", action="store_true")
A = ap.parse_args()
RUN = pathlib.Path(A.run)
norm = lambda w: re.sub(r"[^a-z0-9']", "", w.lower())
FILL = {"um", "uh", "ah", "er", "erm", "hmm", "hm", "mm", "umm", "uhh"}
q = lambda v, p: sorted(v)[int(round(p * (len(v) - 1)))] if v else float("nan")


def env(a, sr, hop=0.01):
    n = int(sr * hop); m = len(a) // n
    return np.sqrt((a[:m * n].reshape(m, n) ** 2).mean(1))


mic, sr = sf.read(RUN / "mic.wav", dtype="float32", always_2d=True); mic = mic[:, 0]
inp, isr = sf.read(A.inp, dtype="float32", always_2d=True); inp = inp[:, 0]
em, ei = env(mic, sr), env(inp, isr)
c = np.correlate(em - em.mean(), ei - ei.mean(), "valid") if len(em) > len(ei) else np.correlate(ei - ei.mean(), em - em.mean(), "valid") * -1
off = (int(np.argmax(c)) * 0.01) if len(em) > len(ei) else -(int(np.argmax(-c)) * 0.01)

L = [json.loads(l) for l in open(A.truth)]
truth = [(norm(x), s + off, e + off) for d in L[1:] if d.get("final") for w, s, e in d["words"] for x in w.split() if norm(x)]
tj = json.loads((RUN / "transcript.json").read_text())
allph = tj["phrases"]
ph = [p for p in allph if p.get("tts_start_s") is not None]
seq, owner, pos = [], [], []
for i, p in enumerate(ph):
    ws = [w for w in p["raw"].split() if norm(w)]
    for k, w in enumerate(ws):
        seq.append(norm(w)); owner.append(i); pos.append((k, len(ws)))
sm = difflib.SequenceMatcher(None, [w for w, _, _ in truth], seq, autojunk=False)
first, last, evs = {}, {}, []
for a, b, n in sm.get_matching_blocks():
    for k in range(n):
        i = owner[b + k]; e = truth[a + k][2]; p = ph[i]
        first.setdefault(i, e); last[i] = e
        j, nn = pos[b + k]
        t_out = p["tts_start_s"] + (j / max(1, nn)) * max(0.0, (p.get("tts_end_s") or p["tts_start_s"]) - p["tts_start_s"])
        evs.append((t_out - e) * 1e3)
lag_end = [(p["tts_start_s"] - last[i]) * 1e3 for i, p in enumerate(ph) if i in last]
lag_first = [(p["tts_start_s"] - first[i]) * 1e3 for i, p in enumerate(ph) if i in first]

tts, tsr = sf.read(RUN / "tts.wav", dtype="float32", always_2d=True); tts = tts[:, 0]
on = env(tts, tsr) > 0.006
idx = np.nonzero(on)[0]
gaps = []
if len(idx):
    run = 0
    for j in range(idx[0], idx[-1] + 1):
        if not on[j]:
            run += 1
        else:
            if run * 0.01 > 0.25:
                gaps.append(((j - run) * 0.01, j * 0.01))
            run = 0
m16 = resample_poly(mic, 1, 3).astype(np.float32)
vad = webrtcvad.Vad(2)
vv = np.array([vad.is_speech((np.clip(m16[j:j + 480], -1, 1) * 32767).astype(np.int16).tobytes(), 16000) for j in range(0, len(m16) - 480, 480)])


def input_pause(a, b, need=0.4):
    ia, ib = max(0, int(a / 0.03)), min(len(vv), int(b / 0.03) + 1)
    r = best = 0
    for v in vv[ia:ib]:
        r = 0 if v else r + 1
        best = max(best, r)
    return best * 0.03 >= need


starts = [p["tts_start_s"] for p in ph]
tg, tg_strict = [], []
for a, b in gaps:
    nxt = [k for k, s in enumerate(starts) if s >= b - 0.02]
    w0 = first.get(nxt[0]) if nxt else None
    if w0 is None or not input_pause(w0 - 2.5, w0 - 0.1):
        tg.append((round(a, 2), round(b - a, 2)))
        if w0 is None or not input_pause(w0 - 2.5, w0 - 0.1, 0.25):
            tg_strict.append((round(a, 2), round(b - a, 2)))

def st_words(seg):
    a16 = (np.clip(resample_poly(np.concatenate([np.zeros(4800, np.float32), seg, np.zeros(9600, np.float32)]), 1, 3), -1, 1) * 32767).astype("<i2").tobytes()
    pr_ = subprocess.run([str(HOME / "stream/swift/applestt"), "st"], input=a16, capture_output=True)
    return [norm(x) for l in pr_.stdout.decode().splitlines() if '"final": true' in l or '"final":true' in l for x in json.loads(l)["text"].split()]
fin = [w for w, _, _ in truth if w in FILL]
f_text = f_heard = 0
for p in ph:
    nf = sum(1 for x in (p.get("spoken") or "").split() if norm(x) in FILL)
    if not nf:
        continue
    f_text += nf
    seg = tts[int(p["tts_start_s"] * tsr):int((p.get("tts_end_s") or p["tts_start_s"] + 3) * tsr)]
    if len(seg) > tsr // 10:
        f_heard += min(nf, sum(1 for x in st_words(seg) if x in FILL))

runs_ = []
sil = 0
for k, v in enumerate(vv):
    if not v:
        sil += 1
    else:
        if sil * 0.03 >= 0.8 or (k > 0 and not runs_ and sil == k):
            runs_.append(k * 0.03)
        sil = 0
tw_idx = {}
for a_, b_, n_ in sm.get_matching_blocks():
    for k_ in range(n_):
        tw_idx.setdefault(a_ + k_, owner[b_ + k_])
start_lat = []
for rs in runs_:
    cand = [k_ for k_, (_, s_, e_) in enumerate(truth) if s_ >= rs - 0.15]
    if not cand:
        continue
    for k_ in cand[:3]:
        if k_ in tw_idx:
            start_lat.append(round((ph[tw_idx[k_]]["tts_start_s"] - truth[cand[0]][2]) * 1e3))
            break

fin_t = [(w, e) for w, _, e in truth if w in FILL]
out_f = []
for p in ph:
    for off_, dur in (p.get("fillers_at") or []):
        out_f.append((p["tts_start_s"] + off_, dur))
f_voiced = sum(1 for _, d in out_f if d >= 0.12)
flags, j = [], 0
for w, e in fin_t:
    while j < len(out_f) and out_f[j][0] < e:
        j += 1
    if j < len(out_f) and out_f[j][0] - e < 6:
        flags.append((out_f[j][0] - e) * 1e3); j += 1

a16 = (np.clip(resample_poly(tts, 1, 3), -1, 1) * 32767).astype("<i2").tobytes()
pr = subprocess.run([str(HOME / "stream/swift/applestt"), "st"], input=a16, capture_output=True)
hyp = [norm(x) for l in pr.stdout.decode().splitlines() if '"final": true' in l or '"final":true' in l
       for x in json.loads(l)["text"].split() if norm(x) and norm(x) not in FILL]
ref = [norm(x) for p in ph for x in (p.get("spoken") or "").split() if norm(x) and norm(x) not in FILL]
sm2 = difflib.SequenceMatcher(None, ref, hyp, autojunk=False)
wer = sum(max(i2 - i1, j2 - j1) for t, i1, i2, j1, j2 in sm2.get_opcodes() if t != "equal") / max(1, len(ref))

JUDGE = """You grade one chunk of a live English-to-English interpretation. SOURCE is what a B1 speaker said; OUTPUT is what was spoken for him.
Answer with JSON only: {"level": "A2|B1|B2|C1|C2", "upgraded": true|false, "meaning_kept": true|false, "invented": true|false}
- level: CEFR level of the OUTPUT's vocabulary and structure.
- upgraded: OUTPUT uses clearly more advanced vocabulary or structure than SOURCE. Grammar fixes, punctuation, dropping fillers or repeats alone = false.
- meaning_kept: same facts, numbers, names, negations, question/statement, who does what. Fillers (um, uh) do not count.
- invented: OUTPUT states any fact, reason, opinion or detail that SOURCE does not contain."""
judge = []
if not A.no_judge:
    sys.path.insert(0, str(HOME / "live"))
    from stream import pick_rewriter
    url, model = pick_rewriter("pc", "http://100.100.0.10:8085/v1")
    import urllib.parse
    u = urllib.parse.urlsplit(url)
    for p in ph:
        src = " ".join(w for w in p["raw"].split() if norm(w) not in FILL)
        if len(src.split()) < 3:
            continue
        out = p.get("spoken") or ""
        body = {"model": model, "temperature": 0, "max_tokens": 60, "stream": False, "chat_template_kwargs": {"enable_thinking": False},
                "messages": [{"role": "system", "content": JUDGE}, {"role": "user", "content": f"SOURCE: {src}\nOUTPUT: {out}"}]}
        g = None
        for attempt in range(2):
            try:
                cc = http.client.HTTPConnection(u.hostname, u.port, timeout=15)
                cc.request("POST", u.path + "/chat/completions", json.dumps(body), {"Content-Type": "application/json"})
                t = json.loads(cc.getresponse().read())["choices"][0]["message"]["content"]
                g = json.loads(t[t.index("{"):t.rindex("}") + 1])
                break
            except Exception:
                continue
        judge.append({"src": src, "out": out, "fallback": p.get("fallback", ""), "g": g})
graded = [j for j in judge if j["g"]]
b2up = [j for j in graded if str(j["g"].get("level", "")).upper() in ("B2", "C1", "C2") and j["g"].get("upgraded") and j["g"].get("meaning_kept") and not j["g"].get("invented")]
c1 = [j for j in graded if str(j["g"].get("level", "")).upper() in ("C1", "C2") and j["g"].get("upgraded") and j["g"].get("meaning_kept") and not j["g"].get("invented")]
rw = [j for j in graded if not j["fallback"]]
mean_ok = [j for j in rw if j["g"].get("meaning_kept") and not j["g"].get("invented")]

from rubric import grade as _rgrade
_rg = []
for _p in (P if "P" in dir() and isinstance(P, list) else ph):
    _src = " ".join(w for w in (_p.get("raw") or "").split() if norm(w) not in FILL)
    if len(_src.split()) >= 3 and _p.get("spoken"):
        _rg.append(_rgrade(_src, _p["spoken"]))
b2_rubric = round(sum(1 for g in _rg if g["b2plus"]) / max(1, len(_rg)), 2)
res = {"label": A.label, "b2plus_rubric": b2_rubric, "rubric_n": len(_rg), "when": datetime.datetime.now().strftime("%d %b %H:%M"), "offset_s": round(off, 2), "chunks": len(ph),
       "lag_end_p50": round(q(lag_end, .5)), "lag_end_p90": round(q(lag_end, .9)), "evs_p50": round(q(evs, .5)), "evs_p90": round(q(evs, .9)),
       "lag_first_p50": round(q(lag_first, .5)),
       "stutter250": len(tg), "stutter_not_mirroring": len(tg_strict), "gaps400": len([g for g in tg if g[1] > 0.4]), "gaps600": len([g for g in tg if g[1] > 0.6]), "max_gap": max([g[1] for g in tg], default=0),
       "c1_rate": round(len(c1) / max(1, len(graded)), 2), "b2up_rate": round(len(b2up) / max(1, len(graded)), 2), "graded": len(graded), "meaning_ok": round(len(mean_ok) / max(1, len(rw)), 2),
       "rewritten": len(rw), "fallbacks": sum(1 for p in allph if p.get("fallback")),
       "start_lat_p50": round(q(start_lat, .5)) if start_lat else None, "start_lat": start_lat,
       "fillers_in": len(fin), "fillers_text": f_text, "fillers_heard": f_heard, "reasr_wer": round(wer, 3), "args": A.args}
(RUN / "score.json").write_text(json.dumps({"res": res, "judge": judge, "talk_gaps": tg}, indent=1))
print(json.dumps(res))
md = pathlib.Path("/Users/user/control-room/research/voice-live/selftest.md")
if not md.exists():
    md.write_text("# voice-live streaming self-test (say -> BlackHole -> live.py --engine stream -> file)\n\n"
                  "Targets (lead, 21 Nov 2026): lag p50 <= 1.5 s, no gap > 600 ms, C1 rate >= 0.70, meaning 1.00, fillers kept. "
                  "Columns: see stream/score.py docstring. Runs in ~/cluster/voice-live/stream/runs/self_<label>/.\n\n"
                  "| when | label | chunks | start lat p50 | lag_end p50/p90 | EVS p50 | stutter>250 / gaps >400/>600 (max) | C1 rate (n) | B2+ upgraded | meaning ok (n) | fallbacks | fillers in/text/voiced (lag) | re-ASR WER | args |\n"
                  "|---|---|---|---|---|---|---|---|---|---|---|---|---|\n")
with open(md, "a") as f:
    r = res
    f.write(f"| {r['when']} | {r['label']} | {r['chunks']} | {r.get('start_lat_p50')} | {r['lag_end_p50']}/{r['lag_end_p90']} | {r['evs_p50']} | {r.get('stutter250','-')} / {r['gaps400']}/{r['gaps600']} ({r['max_gap']}) | "
            f"{r['c1_rate']} ({r['graded']}) | {r['b2up_rate']} | {r['meaning_ok']} ({r['rewritten']}) | {r['fallbacks']} | {r['fillers_in']}/{r['fillers_text']}/{r['fillers_heard']} heard | {r['reasr_wer']} | {r['args']} |\n")
