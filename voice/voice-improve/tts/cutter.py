from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import audio as A

ROOT = Path(__file__).resolve().parent.parent
DAY0 = ROOT / "data" / "day0"
SETS = ROOT / "eval" / "sets"
MIN_S, MAX_S, MIN_SNR_DB = 10.0, 25.0, 20.0
XCORR_THR = 0.5
MARGIN_S = 1.0


@dataclass
class Candidate:
    id: str
    session: str
    t0: float
    t1: float
    snr_db: float
    wav: np.ndarray = field(repr=False, default=None)

    @property
    def dur(self) -> float:
        return self.t1 - self.t0

    def row(self) -> dict:
        return {"id": self.id, "session": self.session, "dur": round(self.dur, 2), "snr_db": round(self.snr_db, 1)}


def heldout_ids(sets_dir: Path = SETS) -> list[str]:
    d = json.loads((Path(sets_dir) / "day0_audio.json").read_text())
    return sorted(set(d["gate_clips"]) | set(d["locked_clips"]))


def siri_sessions(sets_dir: Path = SETS) -> set[str]:
    d = json.loads((Path(sets_dir) / "day0_audio.json").read_text())
    return {s["id"] for s in d["sessions"] if s.get("siri_selftest")}


def find_overlaps(x: np.ndarray, excluded: list[np.ndarray]) -> tuple[list[tuple[float, float]], float]:
    from scipy.signal import fftconvolve
    c2 = np.concatenate([[0.0], np.cumsum(x.astype(np.float64) ** 2)])
    hits, best = [], 0.0
    for e in excluded:
        n = len(e)
        if n < 8000 or len(x) < n:
            continue
        en = float(np.sqrt((e.astype(np.float64) ** 2).sum())) + 1e-9
        cc = fftconvolve(x, e[::-1], mode="valid")
        loc = np.sqrt(np.maximum(c2[n:] - c2[:-n], 1e-9))
        r = np.abs(cc) / (en * loc)
        k = int(r.argmax())
        best = max(best, float(r[k]))
        if r[k] >= XCORR_THR:
            hits.append((k / A.SR - MARGIN_S, (k + n) / A.SR + MARGIN_S))
    return hits, best


def windows(x: np.ndarray, min_s: float = MIN_S, max_s: float = MAX_S) -> list[tuple[int, int]]:
    cuts = [0] + A.pause_points(x) + [len(x)]
    out, i = [], 0
    while i < len(cuts) - 1:
        a, j, best = cuts[i], i + 1, None
        while j < len(cuts) and (cuts[j] - a) / A.SR <= max_s:
            if (cuts[j] - a) / A.SR >= min_s:
                best = j
            j += 1
        if best is None:
            i += 1
            continue
        out.append((a, cuts[best]))
        i = best
    return out


def cut_session(sid: str, x: np.ndarray, overlaps=(), min_snr: float = MIN_SNR_DB, stats: dict | None = None) -> list[Candidate]:
    st = stats if stats is not None else {}
    keep = []
    for a, b in windows(x):
        st["windows"] = st.get("windows", 0) + 1
        t0, t1 = a / A.SR, b / A.SR
        if any(t0 < hi and t1 > lo for lo, hi in overlaps):
            st["dropped_heldout_overlap"] = st.get("dropped_heldout_overlap", 0) + 1
            continue
        seg = x[a:b]
        if A.clipping(seg):
            st["dropped_clipping"] = st.get("dropped_clipping", 0) + 1
            continue
        snr = A.snr_db(seg)
        if snr < min_snr:
            st["dropped_snr"] = st.get("dropped_snr", 0) + 1
            continue
        keep.append(Candidate(f"{sid}@{int(t0 * 1000)}", sid, t0, t1, snr, seg.copy()))
    return keep


def cut_all(day0: Path = DAY0, sets_dir: Path = SETS, stats: dict | None = None) -> list[Candidate]:
    day0 = Path(day0)
    st = stats if stats is not None else {}
    ids = heldout_ids(sets_dir)
    clips = []
    for i in ids:
        p = day0 / "clips" / f"{i}.flac"
        if not p.exists():
            raise FileNotFoundError(f"held-out clip audio missing: {i}; refusing to cut without the exclusion check")
        clips.append(A.load16(p))
    siri = siri_sessions(sets_dir)
    out, st["sessions"], st["sessions_siri_skipped"] = [], 0, 0
    for p in sorted((day0 / "sessions").glob("s-*.flac")):
        sid = p.stem
        if sid in siri:
            st["sessions_siri_skipped"] += 1
            continue
        st["sessions"] += 1
        x = A.load16(p)
        ov, mx = find_overlaps(x, clips)
        st["max_xcorr"] = max(st.get("max_xcorr", 0.0), round(mx, 3))
        out += cut_session(sid, x, ov, stats=st)
    st["heldout_ids"] = len(ids)
    st["candidates"] = len(out)
    return out
