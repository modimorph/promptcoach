#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import http.client
import io
import json
import math
import os
import re
import subprocess
import sys
import time
import urllib.parse
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVAL = ROOT / "eval"
SETS = EVAL / "sets"
GRADER = SETS / "grader"
STATE = ROOT / "state" / "v2"
BOARD = ROOT / "board"
IN_WSL = Path("/mnt/c").exists()
PC_IP = "100.100.0.10"
EVAL_HDR = {"X-VL-Src": "eval"}
RW_URL = os.environ.get("VI_RW_URL", f"http://{PC_IP}:8097/v1")
ASR_URL = os.environ.get("VI_ASR_URL", "http://127.0.0.1:18790" if IN_WSL else f"http://{PC_IP}:8790")
TTS_URL = os.environ.get("VI_TTS_URL", "http://127.0.0.1:18098" if IN_WSL else f"http://{PC_IP}:8098")
RW_MODEL = "voice-rw"
EVAL_AUDIO = Path("/mnt/c/models/asr/eval") if IN_WSL else None
KEEP = Path.home() / "vi/capture/keep/day0"
ASRLAB_DIRS = [os.environ.get("VI_ASRLAB_DIR", ""), "/mnt/c/cluster/prompt-coach/asr", str(Path.home() / "cluster/prompt-coach/asr")]


class Deadline(Exception):
    pass


def now() -> dt.datetime:
    return dt.datetime.now().astimezone()


def parse_deadline(hhmm: str | None, ref: dt.datetime | None = None) -> dt.datetime | None:
    if not hhmm:
        return None
    ref = ref or now()
    h, m = hhmm.split(":")
    return ref.replace(hour=int(h), minute=int(m), second=0, microsecond=0)


def check_deadline(deadline: dt.datetime | None, clock=None) -> None:
    if deadline is not None and (clock or now)() >= deadline:
        raise Deadline()


def pct(vals: list[float], q: float) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    return s[max(0, math.ceil(q / 100 * len(s)) - 1)]


def mean(v: list[float]) -> float | None:
    return sum(v) / len(v) if v else None


def sha256_file(p: Path) -> str:
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load_json(p: Path):
    return json.loads(Path(p).read_text(encoding="utf-8"))


class Ckpt:

    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self.rows: dict[str, dict] = {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                try:
                    r = json.loads(line)
                    self.rows[r["key"]] = r
                except Exception:
                    pass

    def has(self, key: str) -> bool:
        return key in self.rows

    def add(self, key: str, **kw) -> None:
        r = {"key": key, **kw}
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        self.rows[key] = r


def atomic_write(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, p)


def merge_board(path: Path, key: str, value) -> dict:
    cur = load_json(path) if path.exists() else {}
    cur[key] = value
    cur["updated"] = now().isoformat(timespec="seconds")
    atomic_write(path, cur)
    return cur


_G: dict = {}


def grader():
    if not _G:
        os.environ.setdefault("VI_DICT", str(GRADER / "words"))
        if str(GRADER) not in sys.path:
            sys.path.insert(0, str(GRADER))
        import guard, rw_guard, stream_guard                 # noqa: E401
        _G.update(guard=guard, rw_guard=rw_guard, sg=stream_guard,
                  prompt=(GRADER / "stream_light_v1.txt").read_text(encoding="utf-8").strip())
    return _G


ALLOWED_FIX = set("""a an the to of is are was were am be been being do does did have has had will would can could not no
that it i you he she they we and so but in on at for with by as if than then there this these those my your our their
his her its me us them""".split())


def fidelity_violations(src: str, out: str) -> list[str]:
    g = grader()
    rg = g["rw_guard"]
    a, b = rg.toks(src), rg.toks(out)
    bad = []
    for w in b:
        if w in ALLOWED_FIX or w[0].isdigit():
            continue
        if any(rg.same(w, x) for x in a):
            continue
        bad.append(w)
    return bad


def rw_score(src: str, out: str | None, ratio: float = 1.2) -> dict:
    if not out:
        return {"guard_fail": True, "reason": "none", "viol": [], "formal": [], "edit": None, "n_src": 0, "n_out": 0}
    g = grader()
    ok1, why1 = g["sg"].stream_guard(src, out, ratio)
    ok2, why2, m = g["rw_guard"].check(src, out)
    viol = fidelity_violations(src, out)
    return {"guard_fail": not (ok1 and ok2), "reason": (why1 if not ok1 else why2)[:24], "viol": viol[:6],
            "formal": m["formal"], "edit": m["edit"], "n_src": m["n_src"], "n_out": m["n_out"]}


def rw_aggregate(rows: list[dict]) -> dict:
    if not rows:
        return {"n": 0}
    n = len(rows)
    ms = [r["ms_server"] for r in rows if r.get("ms_server")]
    wall = [r["ms_wall"] for r in rows if r.get("ms_wall")]
    nin = sum(r["n_src"] for r in rows)
    nout = sum(r["n_out"] for r in rows)
    return {"n": n,
            "guard_fail_rate": sum(r["guard_fail"] for r in rows) / n,
            "fidelity_violation_rate": sum(1 for r in rows if r["viol"]) / n,
            "formal_words": sum(len(r["formal"]) for r in rows),
            "edit_ratio_mean": mean([r["edit"] for r in rows if r["edit"] is not None]),
            "len_ratio": nout / max(1, nin),
            "compute_p50_ms": pct(ms, 50), "compute_p90_ms": pct(ms, 90),
            "wall_p50_ms": pct(wall, 50), "wall_p90_ms": pct(wall, 90)}


def rw_user_message(item: dict) -> str:
    prev = (item.get("prev") or "")[-300:] or "(start)"
    return f"Source so far: {prev}\nYour interpretation so far: {prev}\nNEW source clause: {item['src']}"


def rw_call(system: str, user: str, max_tokens: int, url: str = RW_URL, model: str = RW_MODEL, temp: float = 0.1,
            timeout: float = 20.0) -> tuple[str, float, float]:
    u = urllib.parse.urlsplit(url)
    c = http.client.HTTPConnection(u.hostname, u.port, timeout=timeout)
    body = {"model": model, "temperature": temp, "max_tokens": max_tokens, "stream": False,
            "chat_template_kwargs": {"enable_thinking": False},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    t = time.perf_counter()
    c.request("POST", u.path.rstrip("/") + "/chat/completions", json.dumps(body), {"Content-Type": "application/json", **EVAL_HDR})
    j = json.loads(c.getresponse().read())
    wall = (time.perf_counter() - t) * 1e3
    c.close()
    tm = j.get("timings") or {}
    comp = (tm.get("prompt_ms") or 0) + (tm.get("predicted_ms") or 0)
    return j["choices"][0]["message"]["content"].strip(), (comp or wall), wall


def rw_generate(item: dict, call=rw_call, system: str | None = None, extra_examples: str = "") -> dict:
    g = grader()
    system = (system or g["prompt"]) + extra_examples
    n = len(item["src"].split())
    try:
        text, comp, wall = call(system, rw_user_message(item), int(n * 2 * 1.2) + 12)
        out = g["sg"].drop_overlap(((item.get("prev") or "")[-120:]), text.split("\n")[0].strip().strip('"'))
    except Exception as e:
        return {"out": None, "ms_server": None, "ms_wall": None, "error": repr(e)[:60], **rw_score(item["src"], None)}
    return {"out": out, "ms_server": round(comp, 1), "ms_wall": round(wall, 1), **rw_score(item["src"], out)}


def asrlab():
    import importlib
    try:
        return importlib.import_module("asrlab.textnorm"), importlib.import_module("asrlab.metrics")
    except ImportError:
        for d in ASRLAB_DIRS:
            if d and (Path(d) / "asrlab" / "__init__.py").is_file():
                sys.path.insert(0, d)
                return importlib.import_module("asrlab.textnorm"), importlib.import_module("asrlab.metrics")
    raise ImportError("asrlab not found (set VI_ASRLAB_DIR)")


def wer_cer(refs: list[str], hyps: list[str]) -> tuple[float, float]:
    _, m = asrlab()
    return m.wer(refs, hyps), m.cer(refs, hyps)


def resample(a, sr_in: int, sr_out: int = 16000):
    import numpy as np
    if sr_in == sr_out:
        return np.ascontiguousarray(a, dtype="float32")
    try:
        from math import gcd
        from scipy.signal import resample_poly
        g = gcd(sr_in, sr_out)
        return np.ascontiguousarray(resample_poly(a, sr_out // g, sr_in // g), dtype="float32")
    except ImportError:
        import librosa
        return np.ascontiguousarray(librosa.resample(a, orig_sr=sr_in, target_sr=sr_out), dtype="float32")


def read_audio_16k(path: str):
    import numpy as np
    try:
        import soundfile as sf
        a, sr = sf.read(path, dtype="float32", always_2d=True)
        return resample(a.mean(axis=1), sr)
    except Exception:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ar", "16000", "-ac", "1", "-f", "f32le", "-"],
                             check=True, capture_output=True).stdout
        return np.frombuffer(raw, dtype="<f4").copy()


def wav_bytes(a, sr: int = 16000) -> bytes:
    import numpy as np
    import wave
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


def multipart(fields: dict, fname: str, data: bytes) -> tuple[bytes, str]:
    b = uuid.uuid4().hex
    out = b""
    for k, v in fields.items():
        out += f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
    out += f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{fname}"\r\nContent-Type: audio/wav\r\n\r\n'.encode() + data + f"\r\n--{b}--\r\n".encode()
    return out, f"multipart/form-data; boundary={b}"


def asr_call(wav: bytes, url: str = ASR_URL, language: str = "English", timeout: float = 120.0,
             context: str | None = None) -> tuple[str, float]:
    u = urllib.parse.urlsplit(url)
    fields = {"model": "Qwen3-ASR-1.7B", "language": language}
    if context:
        fields["context"] = context
    body, ctype = multipart(fields, "a.wav", wav)
    c = http.client.HTTPConnection(u.hostname, u.port, timeout=timeout)
    t = time.perf_counter()
    c.request("POST", "/v1/audio/transcriptions", body, {"Content-Type": ctype, **EVAL_HDR})
    j = json.loads(c.getresponse().read())
    wall = time.perf_counter() - t
    c.close()
    if "text" not in j:
        raise RuntimeError("asr error: " + str(j)[:80])
    return j["text"], float(j.get("secs") or wall)


def asr_item(item: dict, call=asr_call, load=read_audio_16k, root: Path | None = None) -> dict:
    path = str((root or EVAL_AUDIO) / item["audio"]) if not os.path.isabs(item["audio"]) else item["audio"]
    a = load(path)
    dur = len(a) / 16000
    win = item.get("window_s")
    texts, secs = [], 0.0
    if win:
        step = int(win * 16000)
        for i in range(0, len(a), step):
            t, s = call(wav_bytes(a[i:i + step]))
            texts.append(t); secs += s
    else:
        t, s = call(wav_bytes(a))
        texts.append(t); secs += s
    return {"hyp": " ".join(texts).strip(), "secs": round(secs, 3), "audio_s": round(dur, 2)}


def asr_aggregate(rows: list[dict], refs: dict[str, str]) -> dict:
    ids = [r["id"] for r in rows]
    if not ids:
        return {"n": 0}
    w, c = wer_cer([refs[i] for i in ids], [r["hyp"] for r in rows])
    return {"n": len(ids), "wer": w, "cer": c, "rtf": sum(r["secs"] for r in rows) / max(1e-9, sum(r["audio_s"] for r in rows)),
            "audio_s": round(sum(r["audio_s"] for r in rows), 1)}


def tts_call(text: str, url: str = TTS_URL, timeout: float = 60.0) -> tuple[bytes, float, float, int]:
    u = urllib.parse.urlsplit(url)
    c = http.client.HTTPConnection(u.hostname, u.port, timeout=timeout)
    t = time.perf_counter()
    c.request("POST", "/tts", json.dumps({"text": text}), {"Content-Type": "application/json", **EVAL_HDR})
    r = c.getresponse()
    sr = int(r.getheader("X-Sample-Rate") or 24000)
    first, buf = None, b""
    while True:
        chunk = r.read(4096)
        if chunk and first is None:
            first = (time.perf_counter() - t) * 1e3
        if not chunk:
            break
        buf += chunk
    total = (time.perf_counter() - t) * 1e3
    c.close()
    if r.status != 200 or not buf:
        raise RuntimeError(f"tts http {r.status}")
    return buf, first or total, total, sr


def pcm_to_16k(pcm: bytes, sr: int):
    import numpy as np
    a = np.frombuffer(pcm[: len(pcm) // 2 * 2], dtype="<i2").astype("float32") / 32768.0
    return resample(a, sr)


_ECAPA: dict = {}


def ecapa_embed(a16):
    import torch
    if "m" not in _ECAPA:
        from speechbrain.inference.speaker import EncoderClassifier
        _ECAPA["m"] = EncoderClassifier.from_hparams(source="speechbrain/spkrec-ecapa-voxceleb",
                                                     savedir=os.path.expanduser("~/.cache/sb_ecapa"), run_opts={"device": "cpu"})
    e = _ECAPA["m"].encode_batch(torch.tensor(a16)[None]).squeeze()
    return torch.nn.functional.normalize(e, dim=0)


def cosine(a, b) -> float:
    return float((a * b).sum())


def tts_aggregate(rows: list[dict], clip_ids: list[str]) -> dict:
    if not rows:
        return {"n": 0}
    refs = {r["id"]: r["text"] for r in rows}
    w, c = wer_cer([r["text"] for r in rows], [r["hyp"] for r in rows]) if rows and "hyp" in rows[0] else (None, None)
    sims = {cid: mean([r["sim"][cid] for r in rows if cid in r.get("sim", {})]) for cid in clip_ids}
    sims = {k: v for k, v in sims.items() if v is not None}
    f = [r["first_ms"] for r in rows]
    return {"n": len(rows), "tts_wer": w, "tts_cer": c, "ecapa_mean": mean(list(sims.values())), "ecapa_clips": sims,
            "ecapa_n_clips": len(sims), "first_audio_p50_ms": pct(f, 50), "first_audio_p90_ms": pct(f, 90),
            "rtf_mean": mean([r["total_ms"] / 1e3 / max(1e-9, r["audio_s"]) for r in rows]),
            "sim2_mean": None, "sim2_clips": None,
            "history": {"ecapa_old_pocket_long_ref": 0.542, "note": "ECAPA 0.542 kept as history (T1, 21 Nov)"}}


def stage_rw(night: int, limit: int | None, deadline, ck_dir: Path, call=rw_call) -> dict:
    items = load_json(SETS / "rw_gate.json")["items"]
    items = items[:limit] if limit else items
    ck = Ckpt(ck_dir / f"baseline-n{night}-rw.jsonl")
    done_all = True
    for it in items:
        if ck.has(it["id"]):
            continue
        try:
            check_deadline(deadline)
        except Deadline:
            done_all = False
            break
        r = rw_generate(it, call=call)
        ck.add(it["id"], session=it["session"], **r)
    rows = [ck.rows[i["id"]] for i in items if i["id"] in ck.rows]
    agg = rw_aggregate(rows)
    agg.update(n_planned=len(items), complete=done_all and len(rows) == len(items), errors=sum(1 for r in rows if r.get("error")))
    return agg


def asr_sets(limit: int | None) -> dict[str, list[dict]]:
    sets = {}
    for key, fname in (("noreg_voxpopuli", "asr_noreg_voxpopuli.json"), ("noreg_earnings22", "asr_noreg_earnings22.json")):
        its = load_json(SETS / fname)["items"]
        sets[key] = its[:limit] if limit else its
    sets["dictation_gold"] = gold_items(limit)
    return sets


def gold_items(limit: int | None) -> list[dict]:
    try:
        for d in ASRLAB_DIRS:
            if d and (Path(d) / "asrlab" / "__init__.py").is_file():
                sys.path.insert(0, d)
        from asrlab import store
        r = store.root(None)
        g = store.gold(r)
    except Exception:
        return []
    salt = load_salt()
    out = []
    for k, v in sorted(g.items()):
        if v["status"] == "unusable" or hash_bucket(k, salt) < 0.30:
            continue
        p = store.audio_path(r, v["audio_ref"])
        if p.exists():
            out.append({"id": k, "block": v.get("session") or k.split("-")[0], "audio": str(p), "ref": v["gold"]})
    return out[:limit] if limit else out


def hash_bucket(i: str, salt: str) -> float:
    return int(hashlib.sha256(f"{salt}:{i}".encode()).hexdigest()[:8], 16) / 2 ** 32


def load_salt() -> str:
    sys.path.insert(0, str(EVAL))
    import build_sets
    return build_sets.load_salt()[0]


def stage_asr(night: int, limit: int | None, deadline, ck_dir: Path, call=asr_call, load=read_audio_16k, root: Path | None = None) -> dict:
    out = {}
    for name, items in asr_sets(limit).items():
        ck = Ckpt(ck_dir / f"baseline-n{night}-asr-{name}.jsonl")
        complete = True
        for it in items:
            if ck.has(it["id"]):
                continue
            try:
                check_deadline(deadline)
            except Deadline:
                complete = False
                break
            try:
                r = asr_item(it, call=call, load=load, root=root)
            except Exception as e:
                ck.add(it["id"], error=repr(e)[:80], hyp="", secs=0.0, audio_s=0.0, block=it.get("block"))
                continue
            ck.add(it["id"], block=it.get("block"), **r)
        rows = [{"id": i["id"], **ck.rows[i["id"]]} for i in items if i["id"] in ck.rows and not ck.rows[i["id"]].get("error")]
        agg = asr_aggregate(rows, {i["id"]: i["ref"] for i in items})
        agg.update(n_planned=len(items), complete=complete and len(ck.rows) >= len(items),
                   errors=sum(1 for i in items if ck.rows.get(i["id"], {}).get("error")))
        out[name] = agg
    return out


def stage_tts(night: int, limit: int | None, deadline, ck_dir: Path, tts=tts_call, asr=asr_call, embed=None, keep: Path | None = None) -> dict:
    gate = load_json(SETS / "tts_gate.json")
    texts = gate["texts"][:limit] if limit else gate["texts"]
    clips = gate["clips"][:limit] if limit else gate["clips"]
    keep = keep or KEEP
    embed = embed or ecapa_embed
    ck = Ckpt(ck_dir / f"baseline-n{night}-tts.jsonl")
    import soundfile as sf
    ref_emb = {}
    for c in clips:
        a, sr = sf.read(str(keep / "gate" / f"{c['id']}.flac"), dtype="float32", always_2d=True)
        ref_emb[c["id"]] = embed(resample(a.mean(axis=1), sr))
    complete = True
    for t in texts:
        if ck.has(t["id"]):
            continue
        try:
            check_deadline(deadline)
        except Deadline:
            complete = False
            break
        try:
            pcm, first, total, sr = tts(t["text"])
            a16 = pcm_to_16k(pcm, sr)
            hyp, _ = asr(wav_bytes(a16))
            e = embed(a16)
            ck.add(t["id"], text=t["text"], hyp=hyp, first_ms=round(first, 1), total_ms=round(total, 1),
                   audio_s=round(len(pcm) / 2 / sr, 2), sim={cid: round(cosine(e, r), 4) for cid, r in ref_emb.items()})
        except Exception as ex:
            ck.add(t["id"], text=t["text"], error=repr(ex)[:80])
    rows = [{"id": t["id"], **ck.rows[t["id"]]} for t in texts if t["id"] in ck.rows and not ck.rows[t["id"]].get("error")]
    agg = tts_aggregate(rows, [c["id"] for c in clips])
    agg.update(n_planned=len(texts), complete=complete and len(ck.rows) >= len(texts),
               errors=sum(1 for t in texts if ck.rows.get(t["id"], {}).get("error")))
    return agg


def provenance() -> dict:
    p = {"sets_sha256": (SETS / "SETS.sha256").read_text().strip() if (SETS / "SETS.sha256").exists() else None,
         "manifest_sha256": (EVAL / "locked" / "MANIFEST.sha256").read_text().strip() if (EVAL / "locked" / "MANIFEST.sha256").exists() else None,
         "protocol_sha256": sha256_file(EVAL / "protocol.toml") if (EVAL / "protocol.toml").exists() else None,
         "grader": GRADER_VERSION, "grader_files": {f.name: sha256_file(f)[:16] for f in sorted(GRADER.glob("*")) if f.is_file()},
         "endpoints": {"rw": RW_URL, "asr": ASR_URL, "tts": TTS_URL}}
    return p


GRADER_VERSION = "v2.0"


def reexec_in_tts_env(argv: list[str]) -> int:
    py = os.path.expanduser("~/tts/bin/python")
    return subprocess.call([py, str(Path(__file__).resolve())] + argv)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--night", type=int, default=1)
    ap.add_argument("--deadline", help="HH:MM today; stop cleanly at that time")
    ap.add_argument("--models", default="rw,asr,tts")
    ap.add_argument("--limit", type=int, help="first N items per set (dry run; writes under state/v2, not board/)")
    ap.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    deadline = parse_deadline(a.deadline)
    models = a.models.split(",")
    STATE.mkdir(parents=True, exist_ok=True)
    res = {}
    t0 = time.time()
    if "rw" in models:
        res["rewriter"] = stage_rw(a.night, a.limit, deadline, STATE)
        print("rewriter", json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in res["rewriter"].items()}))
    if "asr" in models:
        res["asr"] = stage_asr(a.night, a.limit, deadline, STATE)
        for k, v in res["asr"].items():
            print("asr", k, json.dumps({kk: (round(vv, 4) if isinstance(vv, float) else vv) for kk, vv in v.items()}))
    if "tts" in models:
        try:
            import speechbrain  # noqa: F401
            res["tts"] = stage_tts(a.night, a.limit, deadline, STATE)
        except ImportError:
            args = ["--night", str(a.night), "--models", "tts", "--child"] + (["--deadline", a.deadline] if a.deadline else []) + (["--limit", str(a.limit)] if a.limit else [])
            rc = reexec_in_tts_env(args)
            tpart = STATE / f"baseline-n{a.night}-tts-result.json"
            res["tts"] = load_json(tpart) if tpart.exists() else {"n": 0, "error": f"tts env rc={rc}"}
            print("tts (via ~/tts)", json.dumps({k: v for k, v in res["tts"].items() if not isinstance(v, dict)}))
        else:
            atomic_write(STATE / f"baseline-n{a.night}-tts-result.json", res["tts"])
            print("tts", json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in res["tts"].items() if not isinstance(v, dict)}))
    if a.child:
        return 0
    out = {"night": a.night, "deadline": a.deadline, "limit": a.limit, "results": res, "provenance": provenance(),
           "elapsed_s": round(time.time() - t0, 1), "stopped_at_deadline": bool(deadline and now() >= deadline)}
    if a.limit:
        atomic_write(STATE / f"dryrun-baseline-{now().strftime('%H%M%S')}.json", out)
    else:
        board = BOARD / "baselines.json"
        merge_board(board, "day0", {**res, "night": a.night, "provenance": out["provenance"], "stopped_at_deadline": out["stopped_at_deadline"]})
        print("wrote", board)
    return 0


if __name__ == "__main__":
    sys.exit(main())
