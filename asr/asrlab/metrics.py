import math
import random

from .align import edit_counts
from .textnorm import norm, norm_words


def wer(refs: list[str], hyps: list[str]) -> float:
    e = n = 0
    for r, h in zip(refs, hyps, strict=True):
        c = edit_counts(norm_words(r), norm_words(h)); e += c["edits"]; n += c["n_ref"]
    return e / n if n else 0.0


def cer(refs: list[str], hyps: list[str]) -> float:
    e = n = 0
    for r, h in zip(refs, hyps, strict=True):
        c = edit_counts(list(norm(r)), list(norm(h))); e += c["edits"]; n += c["n_ref"]
    return e / n if n else 0.0


def utt_counts(refs, hyps):
    out = []
    for r, h in zip(refs, hyps, strict=True):
        c = edit_counts(norm_words(r), norm_words(h)); out.append((c["edits"], c["n_ref"], c["ins"]))
    return out


def _has(text_norm: str, term_norm: str) -> bool:
    return bool(term_norm) and f" {term_norm} " in f" {text_norm} "


def entity_scores(refs: list[str], hyps: list[str], terms: list[str]) -> dict:
    tn = [t for t in {norm(t) for t in terms} if t]
    hit = tot = fa = checked = 0
    for r, h in zip(refs, hyps, strict=True):
        rn, hn = norm(r), norm(h)
        for t in tn:
            in_r, in_h = _has(rn, t), _has(hn, t)
            if in_r:
                tot += 1; hit += in_h
            else:
                checked += 1; fa += in_h
    return {"recall": hit / tot if tot else None, "n_entities": tot, "false_alarm": fa / checked if checked else 0.0,
            "false_alarms": fa}


def paired_bootstrap(refs, hyp_a, hyp_b, n: int = 2000, seed: int = 7) -> dict:
    ca, cb = utt_counts(refs, hyp_a), utt_counts(refs, hyp_b)
    k = len(ca)
    if k == 0:
        return {"delta": None, "lo": None, "hi": None, "n": 0}
    rng = random.Random(seed)

    def d(idx):
        na = sum(ca[i][1] for i in idx) or 1
        return sum(ca[i][0] for i in idx) / na - sum(cb[i][0] for i in idx) / na
    full = d(range(k))
    ds = sorted(d([rng.randrange(k) for _ in range(k)]) for _ in range(n))
    return {"delta": full, "lo": ds[int(0.025 * n)], "hi": ds[int(0.975 * n) - 1], "n": k}


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float | None, float | None]:
    if n == 0:
        return None, None
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return c - h, c + h
