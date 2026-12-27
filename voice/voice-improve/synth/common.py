from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ARMS = ROOT / "queue" / "arms.toml"
DATA = HERE / "data"

DEFAULT_JITTER = {"speed_min": 0.92, "speed_max": 1.08, "gain_db_min": -3.0, "gain_db_max": 3.0, "source": "default"}


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for ch in iter(lambda: f.read(1 << 20), b""):
            h.update(ch)
    return h.hexdigest()


def text_sha(s: str) -> str:
    return sha256_bytes(s.encode("utf-8"))


def load_jitter(arms_path=ARMS) -> dict:
    try:
        text = Path(arms_path).read_text(encoding="utf-8")
        try:
            import tomllib
        except ImportError:
            try:
                import tomli as tomllib
            except ImportError:
                tomllib = None
        if tomllib:
            j = (tomllib.loads(text).get("synth") or {}).get("jitter")
        else:
            j, inside = {}, False
            for ln in text.splitlines():
                s = ln.split("#")[0].strip()
                if s.startswith("["):
                    inside = s == "[synth.jitter]"
                elif inside and "=" in s:
                    k, v = (x.strip() for x in s.split("=", 1))
                    j[k] = float(v)
        if j:
            out = dict(DEFAULT_JITTER, **j)
            out["source"] = "arms.toml"
            return out
    except Exception:  # noqa: BLE001
        pass
    return dict(DEFAULT_JITTER)


_PUNCT = re.compile(r"[^a-z0-9' ]+")


def norm_text(s: str) -> str:
    s = s.lower().replace("-", " ").replace("’", "'")
    return " ".join(_PUNCT.sub(" ", s).split())


def wer(ref: str, hyp: str) -> float:
    a, b = norm_text(ref).split(), norm_text(hyp).split()
    if not a:
        return 0.0 if not b else 1.0
    prev = list(range(len(b) + 1))
    for i, wa in enumerate(a, 1):
        cur = [i]
        for j, wb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (wa != wb)))
        prev = cur
    return prev[-1] / len(a)


def percentile(xs, p: float) -> float:
    xs = sorted(xs)
    if not xs:
        raise ValueError("empty")
    k = (len(xs) - 1) * p / 100.0
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def lineage_line(batch_id: str, kind: str, ids: list[str], shas: list[str], counts: dict, path=None, note: str = "") -> dict:
    row = {"t": time.strftime("%Y-%m-%dT%H:%M:%S"), "kind": kind, "batch": batch_id, "n": len(ids),
           "ids": sorted(set(ids)), "sha256": sorted(set(shas)), "counts": counts, "note": note}
    p = Path(path) if path else Path(os.environ.get("SYNTH_DATA", DATA)) / "lineage.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(row, sort_keys=True) + "\n")
    return row
