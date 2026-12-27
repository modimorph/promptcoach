from __future__ import annotations

import datetime as dt
import json
import os
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHAMPION = ROOT / "tts" / "champion.json"
MIN_PAIRS = 10


class Stop(Exception):
    pass


def http_post(url: str, timeout: float = 120.0) -> dict:
    req = urllib.request.Request(url, data=b"", method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        raise Stop(f"/reload_voice answered HTTP {e.code}: endpoint absent or refused")
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise Stop(f"/reload_voice unreachable: {type(e).__name__}")


def champion_record(s1: dict, now: str | None = None) -> dict:
    picks = s1.get("picks") or {}
    try:
        k, n = int(picks["k"]), int(picks["n"])
    except (KeyError, TypeError, ValueError):
        raise Stop("decision has no A/B picks {k, n}")
    if n < MIN_PAIRS or not 0 <= k <= n:
        raise Stop(f"{n} labelled pairs < {MIN_PAIRS}")
    if not s1.get("voice_path") or not s1.get("challenger_id"):
        raise Stop("decision lacks voice_path / challenger_id")
    scores = ((s1.get("candidates") or {}).get("challengers") or [{}])[0]
    keep = ("sim2_clips", "sim2_mean", "tts_wer", "first_audio_p50_ms", "first_audio_p90_ms", "embedder")
    return {"id": s1["challenger_id"], "voice": s1["voice_path"], "date": s1.get("date"),
            "scorer": s1.get("scorer"), "picks": {"k": k, "n": n},
            "scores": {x: scores.get(x) for x in keep},
            "promoted_at": now or dt.datetime.now().isoformat(timespec="seconds")}


def _write(path: Path, rec: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(rec, indent=1, default=float))
    os.replace(tmp, path)


def swap(s1: dict, *, champion: Path = CHAMPION, url: str, post=http_post) -> dict:
    champion = Path(champion)
    rec = champion_record(s1)
    pre = post(url)
    if not isinstance(pre, dict) or pre.get("ok") is not True:
        raise Stop(f"preflight reload not ok: {str(pre)[:80]}")
    prev = champion.read_text() if champion.exists() else None
    prev_path = champion.with_name(champion.name + ".prev")
    if prev is not None:
        prev_path.write_text(prev)
    champion.parent.mkdir(parents=True, exist_ok=True)
    _write(champion, rec)

    def restore():
        if prev is None:
            champion.unlink(missing_ok=True)
        else:
            champion.write_text(prev)
    try:
        r = post(url)
    except Exception:
        restore()
        raise
    if not (isinstance(r, dict) and r.get("ok") is True and r.get("voice_id") == rec["id"]):
        restore()
        raise Stop(f"reload did not confirm the new voice: {str(r)[:80]}")
    return {"voice_id": rec["id"], "changed": bool(r.get("changed")), "champion": str(champion)}


def make_hook(url: str, champion: Path = CHAMPION, post=http_post):
    return lambda s1: swap(s1, champion=champion, url=url, post=post)
