from __future__ import annotations

import math

import numpy as np

SR = 16000
FRAME = 400
HOP = 160


def load16(path, sr: int = SR) -> np.ndarray:
    import soundfile as sf
    x, rate = sf.read(str(path), dtype="float32")
    if x.ndim > 1:
        x = x.mean(1)
    return resample(x, rate, sr)


def resample(x: np.ndarray, rate: int, sr: int = SR) -> np.ndarray:
    x = np.asarray(x, dtype=np.float32)
    if rate == sr:
        return np.ascontiguousarray(x)
    from scipy.signal import resample_poly
    g = math.gcd(int(rate), int(sr))
    return np.ascontiguousarray(resample_poly(x, sr // g, int(rate) // g).astype(np.float32))


def frame_db(x: np.ndarray) -> np.ndarray:
    if len(x) < FRAME:
        return np.zeros(0)
    n = 1 + (len(x) - FRAME) // HOP
    idx = np.arange(FRAME)[None, :] + HOP * np.arange(n)[:, None]
    rms = np.sqrt((x[idx].astype(np.float64) ** 2).mean(1) + 1e-12)
    return 20 * np.log10(rms + 1e-9)


def snr_db(x: np.ndarray) -> float:
    d = frame_db(x)
    if len(d) < 20:
        return 0.0
    s = np.sort(d)
    noise = s[: max(1, len(s) // 10)].mean()
    speech = s[len(s) // 2:].mean()
    return float(speech - noise)


def clipping(x: np.ndarray, thr: float = 0.99, min_run: int = 3) -> bool:
    hot = np.abs(x) >= thr
    if hot.sum() < min_run:
        return False
    run = np.convolve(hot.astype(np.int8), np.ones(min_run, dtype=np.int8), mode="valid")
    return bool((run >= min_run).any())


def pause_points(x: np.ndarray, min_pause_s: float = 0.25, margin_db: float = 12.0) -> list[int]:
    d = frame_db(x)
    if len(d) == 0:
        return []
    quiet = d < (np.percentile(d, 90) - margin_db)
    pts, start = [], None
    need = int(min_pause_s * SR / HOP)
    for i, q in enumerate(list(quiet) + [False]):
        if q and start is None:
            start = i
        elif not q and start is not None:
            if i - start >= need:
                pts.append(int(((start + i) / 2) * HOP + FRAME / 2))
            start = None
    return pts
