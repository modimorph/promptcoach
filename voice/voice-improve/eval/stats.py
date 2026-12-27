from __future__ import annotations

import hashlib
import importlib
import math
import os
import random
import sys
from pathlib import Path
from typing import Hashable, Sequence

ROOT = Path(__file__).resolve().parent.parent

_LAB_DIRS = [os.environ.get("VI_COACHLAB_DIR", ""), "~/cluster/prompt-coach/lab", "/mnt/c/cluster/prompt-coach/lab"]
_ASR_DIRS = [os.environ.get("VI_ASRLAB_DIR", ""), "~/cluster/prompt-coach/asr", "/mnt/c/cluster/prompt-coach/asr"]


def _import(pkg: str, mod: str, dirs: list[str]):
    try:
        return importlib.import_module(f"{pkg}.{mod}")
    except ImportError:
        pass
    for d in dirs:
        if d and (Path(d).expanduser() / pkg / "__init__.py").is_file():
            sys.path.insert(0, str(Path(d).expanduser()))
            return importlib.import_module(f"{pkg}.{mod}")
    raise ImportError(f"{pkg}.{mod} not found (tried {[d for d in dirs if d]}; set VI_{pkg.upper()}_DIR)")


def file_sha256(path: str | os.PathLike) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def hash_bucket(item_id: str, salt: str) -> float:
    return int(hashlib.sha256(f"{salt}:{item_id}".encode()).hexdigest()[:8], 16) / 2 ** 32


def _pct_idx(m: int, alpha: float) -> tuple[int, int]:
    return int(math.floor(alpha / 2 * m)), max(0, int(math.ceil((1 - alpha / 2) * m)) - 1)


def _as_pair(x) -> tuple[float, float]:
    if isinstance(x, (tuple, list)):
        return float(x[0]), float(x[1])
    return float(x), 1.0


def block_bootstrap(a: Sequence, b: Sequence, blocks: Sequence[Hashable], n: int = 4000, seed: int | None = None,
                    rel: bool = False, alpha: float = 0.05) -> tuple[float, float, float]:
    if seed is None:
        raise ValueError("seed is required (protocol [bootstrap].seed)")
    if not (len(a) == len(b) == len(blocks)):
        raise ValueError(f"length mismatch: a={len(a)} b={len(b)} blocks={len(blocks)}")
    if not a:
        raise ValueError("empty input")
    sums: dict = {}
    for x, y, k in zip(a, b, blocks):
        an, ad = _as_pair(x)
        bn, bd = _as_pair(y)
        s = sums.setdefault(k, [0.0, 0.0, 0.0, 0.0])
        s[0] += an; s[1] += ad; s[2] += bn; s[3] += bd
    rows = list(sums.values())

    def stat(an, ad, bn, bd):
        if ad == 0 or bd == 0:
            return None
        sa, sb = an / ad, bn / bd
        if rel:
            return None if sa == 0 else (sb - sa) / sa
        return sb - sa

    tot = [sum(r[j] for r in rows) for j in range(4)]
    delta = stat(*tot)
    if delta is None:
        raise ValueError("statistic undefined on the full sample (zero denominator or zero champion score with rel=True)")
    rng = random.Random(seed)
    k = len(rows)
    ds = []
    for _ in range(n):
        an = ad = bn = bd = 0.0
        for _ in range(k):
            r = rows[rng.randrange(k)]
            an += r[0]; ad += r[1]; bn += r[2]; bd += r[3]
        v = stat(an, ad, bn, bd)
        if v is not None:
            ds.append(v)
    if not ds:
        raise ValueError("every resample was undefined")
    ds.sort()
    lo_i, hi_i = _pct_idx(len(ds), alpha)
    return delta, ds[lo_i], ds[hi_i]


def ci_half(lo: float, hi: float) -> float:
    return (hi - lo) / 2


def mde(aa_gap: float | None, ci_half: float) -> float:
    if aa_gap is None:
        raise ValueError("no A/A noise floor: MDE undefined, promotion not allowed")
    if ci_half is None or ci_half < 0 or math.isnan(ci_half):
        raise ValueError(f"bad CI half-width: {ci_half}")
    return max(abs(float(aa_gap)), float(ci_half))


def binom_one_sided(k: int, n: int, p: float = 0.5) -> float:
    if not 0 <= k <= n:
        raise ValueError(f"need 0 <= k <= n, got k={k} n={n}")
    return sum(math.comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))


def percentile(values: Sequence[float], q: float) -> float:
    if not values:
        raise ValueError("empty")
    v = sorted(values)
    return v[max(0, math.ceil(q / 100 * len(v)) - 1)]


def _textnorm(expected_sha: str | None):
    tn = _import("asrlab", "textnorm", _ASR_DIRS)
    if expected_sha is not None:
        got = file_sha256(tn.__file__)
        if got != expected_sha:
            raise RuntimeError(f"asrlab/textnorm.py sha256 {got[:12]} != protocol pin {expected_sha[:12]}: WER would drift")
    return tn


def wer_counts(refs: Sequence[str], hyps: Sequence[str], textnorm_sha: str | None) -> list[tuple[int, int]]:
    tn = _textnorm(textnorm_sha)
    al = _import("asrlab", "align", _ASR_DIRS)
    if len(refs) != len(hyps):
        raise ValueError("refs and hyps differ in length")
    out = []
    for r, h in zip(refs, hyps):
        c = al.edit_counts(tn.norm_words(r), tn.norm_words(h))
        out.append((c["edits"], c["n_ref"]))
    return out


def wer_rel(champ: Sequence[tuple[int, int]], chall: Sequence[tuple[int, int]], blocks: Sequence[Hashable],
            n: int = 4000, seed: int | None = None, alpha: float = 0.05) -> dict:
    rel, lo, hi = block_bootstrap(champ, chall, blocks, n=n, seed=seed, rel=True, alpha=alpha)
    ra, rb = sum(c[1] for c in champ) or 1, sum(c[1] for c in chall) or 1
    return {"wer_champ": sum(c[0] for c in champ) / ra, "wer_chall": sum(c[0] for c in chall) / rb,
            "rel": rel, "lo": lo, "hi": hi, "n_utts": len(champ), "n_blocks": len(set(blocks))}


def ppi_winrate(human: Sequence[float], judge_all: Sequence[float] | None = None, judge_lab: Sequence[float] | None = None,
                n: int = 4000, seed: int | None = None, rect_scale: float = 1.0) -> dict:
    if seed is None:
        raise ValueError("seed is required")
    ev = _import("coachlab", "evidence", _LAB_DIRS)
    return ev.ppi_mean(list(judge_all) if judge_all else None, list(judge_lab) if judge_lab is not None else None,
                       list(human), n, seed, rect_scale=rect_scale)
