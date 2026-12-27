from __future__ import annotations

import datetime as dt
import os
import random
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from . import common as C

SR = 16000
ALLOWED_KINDS = ("verified", "pseudo")


class GpuSlotError(RuntimeError):
    pass


def select_texts(rows: list[dict]) -> tuple[list[dict], dict]:
    keep, c = [], {"in": len(rows), "verified": 0, "pseudo_vote": 0, "drop_unvoted": 0, "drop_kind": 0, "drop_empty": 0}
    seen = set()
    for r in rows:
        if r.get("kind") not in ALLOWED_KINDS:
            c["drop_kind"] += 1
        elif not (r.get("text") or "").strip() or not r.get("utt_id"):
            c["drop_empty"] += 1
        elif r["kind"] == "pseudo" and r.get("vote_passed") is not True:
            c["drop_unvoted"] += 1
        elif r["utt_id"] in seen:
            c["drop_empty"] += 1
        else:
            seen.add(r["utt_id"])
            keep.append(r)
            c["verified" if r["kind"] == "verified" else "pseudo_vote"] += 1
    return keep, c


def jitter(rng: random.Random, b: dict) -> dict:
    return {"speed": round(rng.uniform(b["speed_min"], b["speed_max"]), 4),
            "gain_db": round(rng.uniform(b["gain_db_min"], b["gain_db_max"]), 3)}


def resample(x: np.ndarray, sr_in: int, sr_out: int) -> np.ndarray:
    if sr_in == sr_out or len(x) == 0:
        return x.astype(np.float32)
    try:
        from scipy.signal import resample_poly
        from math import gcd
        g = gcd(sr_in, sr_out)
        return resample_poly(x, sr_out // g, sr_in // g).astype(np.float32)
    except ImportError:
        n = int(round(len(x) * sr_out / sr_in))
        return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


def apply_jitter(x: np.ndarray, sr: int, j: dict) -> np.ndarray:
    y = resample(x, int(round(sr * j["speed"])), sr) if abs(j["speed"] - 1.0) > 1e-6 else x.astype(np.float32)
    y = y * (10 ** (j["gain_db"] / 20.0))
    peak = float(np.max(np.abs(y))) if len(y) else 0.0
    if peak > 0.99:
        y = y * (0.99 / peak)
    return y.astype(np.float32)


class Engine:
    name = "base"
    voice_state_id = ""
    gpu = False

    def synth(self, text: str) -> tuple[np.ndarray, int]:
        raise NotImplementedError


class CmdEngine(Engine):

    def __init__(self, name: str, voice_state_id: str, cmd_env: str, gpu: bool):
        self.name, self.voice_state_id, self.gpu, self.cmd_env = name, voice_state_id, gpu, cmd_env

    def synth(self, text):
        import soundfile as sf
        tpl = os.environ.get(self.cmd_env)
        if not tpl:
            raise RuntimeError(f"{self.cmd_env} not set (engine command is configured on the PC): pending")
        with tempfile.TemporaryDirectory() as d:
            tf, out = Path(d) / "t.txt", Path(d) / "o.wav"
            tf.write_text(text, encoding="utf-8")
            subprocess.run(tpl.format(text_file=str(tf), out=str(out)), shell=True, check=True, timeout=300,
                           capture_output=True)
            x, sr = sf.read(str(out), dtype="float32")
        return (x.mean(axis=1) if x.ndim > 1 else x), sr


def pocket_engine(voice_state_id: str) -> Engine:
    return CmdEngine("pocket", voice_state_id, "SYNTH_POCKET_CMD", gpu=False)


def voxcpm2_engine(voice_state_id: str) -> Engine:
    return CmdEngine("voxcpm2", voice_state_id, "SYNTH_VOXCPM2_CMD", gpu=True)


def gpu_slot_ok(now: dt.datetime | None = None, gpu_busy: bool = False) -> bool:
    now = now or dt.datetime.now()
    return now.hour == 18 and not gpu_busy


def render_batch(texts: list[dict], engine: Engine, out_dir, n: int, seed: int = 11, bounds: dict | None = None,
                 now: dt.datetime | None = None, gpu_busy: bool = False) -> tuple[list[dict], dict]:
    import soundfile as sf
    if engine.gpu and not gpu_slot_ok(now, gpu_busy):
        raise GpuSlotError("GPU TTS only in 18:00-19:00 with no other GPU job")
    b = bounds or C.load_jitter()
    rng = random.Random(seed)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    recs, fail = [], 0
    pool = list(texts)
    rng.shuffle(pool)
    for t in pool[:n]:
        try:
            x, sr = engine.synth(t["text"])
        except GpuSlotError:
            raise
        except Exception:  # noqa: BLE001
            fail += 1
            continue
        j = jitter(rng, b)
        y = apply_jitter(resample(x, sr, SR), SR, j)
        cid = f"syn-asr-{engine.name}-{C.text_sha(t['utt_id'] + engine.name + str(seed))[:10]}"
        p = out_dir / f"{cid}.flac"
        sf.write(str(p), y, SR, format="FLAC", subtype="PCM_16")
        recs.append({"id": cid, "source_id": t["utt_id"], "source_kind": t["kind"], "engine": engine.name,
                     "voice_state_id": engine.voice_state_id, "speed": j["speed"], "gain_db": j["gain_db"],
                     "path": str(p), "sha256": C.sha256_file(p), "dur_s": round(len(y) / SR, 3),
                     "text_sha256": C.text_sha(t["text"]), "date": (now or dt.datetime.now()).strftime("%Y-%m-%d"),
                     "synthetic": True})
    return recs, {"engine": engine.name, "asked": min(n, len(pool)), "rendered": len(recs), "failed": fail,
                  "jitter_source": b.get("source")}
