#!/usr/bin/env python3
"""Turn-taking score for one replay of one recording. Read-only on its inputs."""
import argparse
import difflib
import json
import pathlib
import re
import subprocess
import sys

import numpy as np
import soundfile as sf

HOME = pathlib.Path(__file__).resolve().parent.parent
REF = HOME / "bench/ref"
FR = 0.01
NORM = lambda w: re.sub(r"[^a-z0-9']", "", w.lower())
FILL = {"um", "uh", "ah", "er", "erm", "eh", "hmm", "hm", "mm", "mhm", "uhm", "umm", "uhh", "ahh", "hmmm"}


def rms_db(a, sr):
    n = int(sr * FR)
    k = len(a) // n
    r = np.sqrt((a[:k * n].reshape(k, n).astype(np.float64) ** 2).mean(1)) + 1e-9
    return 20 * np.log10(r)


def close_gaps(m, max_gap):
    m = m.copy()
    idx = np.nonzero(m)[0]
    if len(idx) < 2:
        return m
    d = np.diff(idx)
    for j in np.nonzero((d > 1) & (d <= max_gap + 1))[0]:
        m[idx[j]:idx[j + 1]] = True
    return m


def runs(m):
    d = np.diff(np.concatenate([[0], m.astype(np.int8), [0]]))
    return list(zip(np.nonzero(d == 1)[0], np.nonzero(d == -1)[0]))


def drop_short(m, min_len):
    m = m.copy()
    for s, e in runs(m):
        if e - s < min_len:
            m[s:e] = False
    return m


def speech_mask(mic, sr, margin=12.0):
    db = rms_db(mic, sr)
    real = db[db > -100]
    floor = float(np.percentile(real if len(real) else db, 15))
    m = db > floor + margin
    m = drop_short(close_gaps(m, 25), 8)
    return m, floor


def heard_mask(out, sr, thr=0.006):
    db = rms_db(out, sr)
    return close_gaps(db > 20 * np.log10(thr), 15)


def reference(rec_dir):
    rec_dir = pathlib.Path(rec_dir)
    REF.mkdir(parents=True, exist_ok=True)
    cache = REF / f"{rec_dir.name}.json"
    if cache.exists():
        return [tuple(x) for x in json.loads(cache.read_text())]
    a, sr = sf.read(rec_dir / "mic.wav", dtype="float32", always_2d=True)
    a = a[:, 0]
    from scipy.signal import resample_poly
    a16 = resample_poly(a, 16000, sr).astype(np.float32)
    pcm = (np.clip(a16, -1, 1) * 32767).astype("<i2").tobytes()
    p = subprocess.run([str(HOME / "stream/swift/applestt"), "st"], input=pcm, capture_output=True, timeout=300)
    words = []
    for line in p.stdout.decode().splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("final") and d.get("words"):
            for w, s, e in d["words"]:
                w = w.strip()
                if NORM(w):
                    words.append((w, round(s, 3), round(e, 3)))
    cache.write_text(json.dumps(words))
    return words


def pct(v, q):
    v = sorted(x for x in v if x is not None)
    if not v:
        return None
    return round(float(np.percentile(v, q)), 3)


def score(run_dir, rec_dir, turn_s=1.5, ft_s=1.0, miss_s=2.5):
    run_dir, rec_dir = pathlib.Path(run_dir), pathlib.Path(rec_dir)
    mic, sr = sf.read(rec_dir / "mic.wav", dtype="float32", always_2d=True)
    mic = mic[:, 0]
    out, osr = sf.read(run_dir / "out.wav", dtype="float32", always_2d=True)
    out = out[:, 0]
    sp, floor = speech_mask(mic, sr)
    hd = heard_mask(out, osr)
    n = max(len(sp), len(hd))
    sp = np.pad(sp, (0, n - len(sp)))
    hd = np.pad(hd, (0, n - len(hd)))
    sp_dil = close_gaps(sp, 0)
    for s, e in runs(sp):
        sp_dil[max(0, s - 10):min(n, e + 10)] = True
    ov = hd & sp_dil
    overlap_s = round(float(ov.sum()) * FR, 2)
    ov_events = [(round(s * FR, 2), round((e - s) * FR, 2)) for s, e in runs(hd & sp) if (e - s) * FR > 0.3]
    units = runs(close_gaps(hd, 40))
    sp_runs = runs(sp)
    sp_on = [s for s, _ in sp_runs]
    chunks = [json.loads(l) for l in (run_dir / "chunktimes.jsonl").read_text().splitlines() if l.strip()] \
        if (run_dir / "chunktimes.jsonl").exists() else []
    chunks.sort(key=lambda c: c["id"])
    ref = reference(rec_dir)
    rn = [NORM(w) for w, _, _ in ref]
    def silence_after(t):
        i = int(t / FR)
        k = 0
        while i < n and sp[i] and k < 50:
            i += 1
            k += 1
        j = i
        while j < n and not sp[j]:
            j += 1
        return (j - i) * FR if j < n else 99.0
    ref_end = []
    for k, (w, s, e) in enumerate(ref):
        nxt = ref[k + 1][1] if k + 1 < len(ref) else None
        end_t = e
        if nxt is not None:
            end_t = min(e, nxt)
        ref_end.append(w[-1:] in ".?!" or k == len(ref) - 1 or silence_after(end_t) >= 1.0)
    cw, owner = [], []
    for ci, c in enumerate(chunks):
        for w in (c.get("words") or (c.get("raw") or "").split()):
            if NORM(w):
                cw.append(NORM(w))
                owner.append(ci)
    sm = difflib.SequenceMatcher(None, cw, rn, autojunk=False)
    c2r = {}
    for a0, b0, size in sm.get_matching_blocks():
        for k in range(size):
            c2r[a0 + k] = b0 + k
    chunk_end_ref = {}
    for ci in range(len(chunks)):
        idx = [k for k in range(len(cw)) if owner[k] == ci]
        mapped = [c2r[k] for k in idx if k in c2r]
        if mapped:
            chunk_end_ref[ci] = max(mapped)
    def chunk_ends_sentence(ci):
        c = chunks[ci]
        last = (c.get("words") or (c.get("raw") or " ").split() or [""])[-1]
        if last[-1:] in ".?!":
            return True
        r = chunk_end_ref.get(ci)
        if c.get("t_start") is not None and c.get("t_asr") is not None:
            win = [k for k, (w, s0, e0) in enumerate(ref) if c["t_start"] - 1.0 <= s0 <= c["t_asr"] and NORM(w) == NORM(last)]
            if win:
                r = win[-1]
        return bool(r is not None and ref_end[r])
    chunk_mid = sum(1 for ci in range(len(chunks)) if not chunk_ends_sentence(ci))

    def plays(c):
        p = c.get("plays")
        if p:
            return p
        return [c["t_out1"]] if c.get("t_out1") is not None else []
    starts_in_speech, false_turn, barge_stops, fragments = [], [], [], []
    for us, ue in units:
        t_on, t_off = us * FR, ue * FR
        in_sp = bool(sp[us]) or sp[us:us + 30].mean() >= 0.5
        if in_sp:
            starts_in_speech.append(round(t_on, 2))
        resumed = [s for s in sp_on if us < s <= us + int(ft_s / FR)]
        if not in_sp and resumed:
            false_turn.append(round(t_on, 2))
        cut = any(s <= ue <= s + 50 for s in sp_on if s > us)
        if cut:
            barge_stops.append(round(t_off, 2))
            continue
        inside = [ci for ci, c in enumerate(chunks) if any(t_on - 0.05 <= p <= t_off for p in plays(c))]
        if inside and not chunk_ends_sentence(max(inside)):
            fragments.append({"t": round(t_off, 2), "chunk": chunks[max(inside)]["id"]})
    turn_ends = [e for (s, e), nx in zip(sp_runs, sp_runs[1:] + [(n + 10 ** 6, 0)]) if (nx[0] - e) * FR >= turn_s]
    eos_first, eos_last, missed, held = [], [], 0, 0
    for e in turn_ends:
        t_e = e * FR
        src_before = [ci for ci, c in enumerate(chunks) if c.get("t_start") is not None and c["t_start"] < t_e]
        if not src_before:
            continue
        pend = [ci for ci in src_before if (chunks[ci].get("spoken") or "").strip()
                and (not plays(chunks[ci]) or max(plays(chunks[ci])) >= t_e - 0.05)]
        if not pend:
            continue
        nxt = [s for s in sp_on if s > e]
        stop = nxt[0] if nxt else n
        if hd[max(0, e - 1)] and hd[min(n - 1, e)]:
            eos_first.append(0.0)
        else:
            j = e
            while j < stop and not hd[j]:
                j += 1
            if j < stop:
                eos_first.append(round((j - e) * FR, 3))
            elif (stop - e) * FR >= miss_s:
                missed += 1
                eos_first.append(round((stop - e) * FR, 3) if nxt else None)
            else:
                held += 1
        last_ci = max(src_before)
        p = plays(chunks[last_ci])
        if p:
            eos_last.append(round(min(x for x in p) - t_e, 3))
    st = {"cut": [], "rw": [], "tts": [], "queue": []}
    for c in chunks:
        if c.get("t_asr") and c.get("t_commitN") is not None:
            st["cut"].append(c["t_asr"] - c["t_commitN"])
        if c.get("t_rw") and c.get("t_rw0"):
            st["rw"].append(c["t_rw"] - c["t_rw0"])
        if c.get("t_tts1") and c.get("t_rw"):
            st["tts"].append(c["t_tts1"] - c["t_rw"])
        if c.get("t_out1") and c.get("t_tts1"):
            st["queue"].append(c["t_out1"] - c["t_tts1"])
    return {
        "rec": rec_dir.name, "seconds": round(len(mic) / sr, 1), "noise_floor_db": round(floor, 1),
        "speech_s": round(float(sp.sum()) * FR, 1), "heard_s": round(float(hd.sum()) * FR, 1),
        "units": len(units), "chunks": len(chunks), "turn_ends": len(turn_ends),
        "overlap_s": overlap_s, "overlap_events": len(ov_events), "starts_in_speech": len(starts_in_speech),
        "false_turn_ends": len(false_turn), "bargein_stops": len(barge_stops), "fragments": len(fragments),
        "chunk_mid": chunk_mid, "eos_first_audio": eos_first, "eos_last_chunk": eos_last, "eos_missed": missed, "eos_held": held,
        "stages_p50": {k: pct(v, 50) for k, v in st.items()}, "stages_p90": {k: pct(v, 90) for k, v in st.items()},
        "detail": {"overlap_events": ov_events, "starts_in_speech": starts_in_speech, "false_turn_ends": false_turn,
                   "fragments": fragments, "turn_ends_s": [round(e * FR, 2) for e in turn_ends]},
    }


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("run_dir")
    p.add_argument("--rec", required=True, help="session dir with his mic.wav")
    p.add_argument("--turn-s", type=float, default=1.5)
    a = p.parse_args()
    r = score(a.run_dir, a.rec, a.turn_s)
    print(json.dumps(r))


if __name__ == "__main__":
    sys.exit(main())
