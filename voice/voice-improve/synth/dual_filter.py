from __future__ import annotations

import json
import urllib.request
import uuid
from pathlib import Path

from . import common as C

BOUND_PERCENTILE = 90
BOUND_CAP = 0.25


def score_clips(clips: list[dict], source_text: dict, asr_a, asr_b) -> list[dict]:
    out = []
    for c in clips:
        ref = source_text[c["source_id"]]
        out.append({**c, "wer_a": round(C.wer(ref, asr_a(c["path"])), 4), "wer_b": round(C.wer(ref, asr_b(c["path"])), 4)})
    return out


def freeze_bound(scored: list[dict], pct: float = BOUND_PERCENTILE, cap: float = BOUND_CAP) -> dict:
    worst = [max(s["wer_a"], s["wer_b"]) for s in scored]
    raw = C.percentile(worst, pct)
    return {"bound_wer": round(min(raw, cap), 4), "raw": round(raw, 4), "pct": pct, "n": len(worst),
            "capped": raw > cap, "p50": round(C.percentile(worst, 50), 4), "max": round(max(worst), 4)}


def apply_bound(scored: list[dict], bound: float) -> tuple[list[dict], dict]:
    counts: dict[str, dict] = {}
    res = []
    for s in scored:
        ok = s["wer_a"] <= bound and s["wer_b"] <= bound
        r = {**s, "verdict": "keep" if ok else "drop"}
        res.append(r)
        e = counts.setdefault(s["engine"], {"keep": 0, "drop": 0})
        e["keep" if ok else "drop"] += 1
    return res, counts


def qwen_asr_http(url: str, timeout: float = 60.0):
    def run(path: str) -> str:
        b = uuid.uuid4().hex
        body = (f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="a.flac"\r\nContent-Type: audio/flac\r\n\r\n'
                .encode() + Path(path).read_bytes() + f"\r\n--{b}--\r\n".encode())
        req = urllib.request.Request(url, data=body, headers={"Content-Type": f"multipart/form-data; boundary={b}"})
        with urllib.request.urlopen(req, timeout=timeout) as r:      # noqa: S310
            return json.loads(r.read().decode("utf-8")).get("text", "")
    return run


def whisper_large_v3(model_path: str | None = None):
    from transformers import pipeline  # noqa: PLC0415
    pipe = pipeline("automatic-speech-recognition", model=model_path or "openai/whisper-large-v3",
                    model_kwargs={"local_files_only": True}, device=0)
    return lambda path: pipe(path, generate_kwargs={"language": "en"})["text"]
