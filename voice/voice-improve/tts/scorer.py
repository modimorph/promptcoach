from __future__ import annotations

import re

import numpy as np

from eval import stats as S

from . import audio as A
from .speaker import cosine


def norm_words(t: str) -> list[str]:
    return re.sub(r"[^a-z0-9' ]+", " ", t.lower().replace("-", " ")).split()


def edit_distance(a: list[str], b: list[str]) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def wer_counts(refs, hyps) -> list[tuple[int, int]]:
    out = []
    for r, h in zip(refs, hyps):
        rw = norm_words(r)
        out.append((edit_distance(rw, norm_words(h)), len(rw)))
    return out


def corpus_wer(counts) -> float | None:
    den = sum(n for _, n in counts)
    return None if den == 0 else sum(e for e, _ in counts) / den


def synth_audio(synth, state, texts) -> list[dict]:
    out = []
    for i, t in enumerate(texts):
        w, sr, ms = synth.generate(state, t)
        out.append({"text_id": i, "wav": A.resample(w, sr, A.SR), "sr": A.SR, "first_ms": ms})
    return out


def score_voice(gen: list[dict], texts, gate_embs: dict, embedder, asr=None) -> dict:
    g = [embedder.embed(x["wav"]) for x in gen]
    clips = {cid: round(float(np.mean([cosine(e, h) for h in g])), 6) for cid, e in sorted(gate_embs.items())}
    lat = [x["first_ms"] for x in gen if x["first_ms"] is not None]
    wer = None
    if asr is not None:
        hyps = [asr(x["wav"], x["sr"]) for x in gen]
        wer = corpus_wer(wer_counts(texts, hyps))
    return {"sim2_clips": clips, "sim2_mean": round(float(np.mean(list(clips.values()))), 6), "tts_wer": wer,
            "first_audio_p50_ms": S.percentile(lat, 50) if lat else None,
            "first_audio_p90_ms": S.percentile(lat, 90) if lat else None, "n_utts": len(gen), "embedder": embedder.name}


def paired_bootstrap(champ_clips: dict, chall_clips: dict, boot: dict) -> dict:
    ids = sorted(set(champ_clips) & set(chall_clips))
    if not ids:
        return {"n": 0}
    d, lo, hi = S.block_bootstrap([champ_clips[i] for i in ids], [chall_clips[i] for i in ids], ids,
                                  n=boot["resamples"], seed=boot["seed"], alpha=boot["alpha"])
    return {"n": len(ids), "delta": round(d, 6), "lo": round(lo, 6), "hi": round(hi, 6)}
