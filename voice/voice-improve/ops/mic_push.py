#!/usr/bin/env python3
import argparse
import datetime
import fcntl
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import time

import numpy as np
import soundfile as sf

HERE = pathlib.Path(__file__).resolve().parent
STATE_DIR = pathlib.Path(os.environ.get("MIC_PUSH_STATE", HERE / "mic_state"))
LOG = pathlib.Path(os.environ.get("MIC_PUSH_LOG", HERE / "mic_push.log"))
SESSIONS = pathlib.Path(os.environ.get("MIC_PUSH_SESSIONS", pathlib.Path.home() / "cluster/voice-live/sessions"))
SR = 16000
MIN_AGE_S = 45
MAX_PER_RUN = 3
MAX_ATTEMPTS = 30
MAX_CACHE_MB = 200
DAY_FLAG_MB = 300
MAX_SEG_S = 20.0
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=3", "pc"]
PC_INBOX = "C:/cluster/voice-improve/inbox/mic"
WSL = r"& 'C:\Program Files\WSL\wsl.exe' -d Ubuntu-24.04 -- env CUDA_VISIBLE_DEVICES= /home/user/tts/bin/python /mnt/c/cluster/voice-improve/ops/mic_ingest.py"


def now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def log(**kw):
    kw = {"ts": now(), **kw}
    try:
        with open(LOG, "a") as f:
            f.write(json.dumps(kw) + "\n")
    except Exception:
        pass


def decode16k(path):
    p = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-threads", "1", "-i", str(path), "-ac", "1", "-ar", str(SR),
                        "-f", "s16le", "-"], capture_output=True, timeout=300)
    if p.returncode != 0:
        raise RuntimeError("ffmpeg decode failed")
    return np.frombuffer(p.stdout, "<i2").astype(np.float32) / 32768.0


def vad_segments(a, sr=SR, frame_ms=30, hang_s=0.3, pad_s=0.2, merge_s=0.6, min_s=0.6, max_s=MAX_SEG_S):
    n = int(sr * frame_ms / 1000)
    nf = len(a) // n
    if nf < 4:
        return []
    fr = a[: nf * n].reshape(nf, n)
    db = 20 * np.log10(np.sqrt(np.mean(fr ** 2, axis=1)) + 1e-9)
    thr = max(float(np.percentile(db, 10)) + 9.0, -48.0)
    on = db > thr
    hang = int(hang_s * 1000 / frame_ms)
    keep = on.copy()
    last = -10 ** 9
    for i in range(nf):
        if on[i]:
            last = i
        elif i - last <= hang:
            keep[i] = True
    segs, st = [], None
    for i, k in enumerate(keep):
        if k and st is None:
            st = i
        if not k and st is not None:
            segs.append([st, i])
            st = None
    if st is not None:
        segs.append([st, nf])
    fs = frame_ms / 1000
    segs = [x for x in segs if on[x[0]:x[1]].sum() * fs >= 0.25]
    segs = [[max(0.0, s * fs - pad_s), min(len(a) / sr, e * fs + pad_s)] for s, e in segs]
    merged = []
    for s, e in segs:
        if merged and s - merged[-1][1] < merge_s:
            merged[-1][1] = e
        else:
            merged.append([s, e])
    out = []
    for s, e in merged:
        if e - s < min_s:
            continue
        while e - s > max_s:
            out.append((s, s + max_s))
            s += max_s
        if e - s >= min_s:
            out.append((s, e))
    return out


def trim_session(src, dst_flac):
    a = decode16k(src)
    segs = vad_segments(a)
    parts, rows, pos = [], [], 0.0
    for s, e in segs:
        x = a[int(s * SR):int(e * SR)]
        parts.append(x)
        rows.append({"orig_start": round(s, 3), "start": round(pos, 3), "secs": round(len(x) / SR, 3)})
        pos += len(x) / SR
    if not parts:
        return {"segments": [], "secs_total": round(len(a) / SR, 2), "secs_speech": 0.0}
    sf.write(str(dst_flac), np.concatenate(parts), SR, format="FLAC", subtype="PCM_16")
    return {"segments": rows, "secs_total": round(len(a) / SR, 2), "secs_speech": round(pos, 2)}


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def load_state():
    try:
        return json.loads((STATE_DIR / "state.json").read_text())
    except Exception:
        return {"sessions": {}}


def save_state(st):
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = STATE_DIR / "state.json.tmp"
    tmp.write_text(json.dumps(st))
    os.replace(tmp, STATE_DIR / "state.json")


def day_bytes(day=None):
    day = day or time.strftime("%Y-%m-%d")
    tot = 0
    try:
        for ln in open(LOG):
            try:
                r = json.loads(ln)
            except Exception:
                continue
            if r.get("ts", "").startswith(day) and r.get("ev") == "uploaded":
                tot += int(r.get("bytes", 0))
    except FileNotFoundError:
        pass
    return tot


def check_day_flag():
    b = day_bytes()
    flag = HERE / "mic_over_300mb.flag"
    if b > DAY_FLAG_MB * 1e6:
        flag.write_text(json.dumps({"day": time.strftime("%Y-%m-%d"), "bytes": b, "limit_mb": DAY_FLAG_MB}))
    return b


def capture_off_local():
    return (STATE_DIR / "capture_off").exists() or os.environ.get("VOICE_LIVE_PRIVATE") == "1"


def session_private(d):
    if (d / "private").exists():
        return True
    try:
        return bool(json.loads((d / "meta.json").read_text()).get("private"))
    except Exception:
        return False


def finished_sessions(root, st, now_t=None):
    now_t = now_t or time.time()
    out = []
    for d in sorted(pathlib.Path(root).glob("????-??-??_??-??-??")):
        if d.name in st["sessions"]:
            continue
        m = d / "mic.wav"
        try:
            s1 = m.stat()
        except FileNotFoundError:
            continue
        if now_t - s1.st_mtime < MIN_AGE_S or s1.st_size < 4096:
            continue
        out.append(d)
    return out


def ssh(cmd, timeout=60, **kw):
    return subprocess.run(SSH + [cmd], capture_output=True, text=True, timeout=timeout, **kw)


def pc_health():
    try:
        p = ssh("curl.exe -s -m 5 http://127.0.0.1:18791/health", timeout=25)
        if p.returncode != 0:
            return None
        return json.loads(p.stdout.replace("\r", ""))
    except Exception:
        return None


def upload(flac, manifest_path, tag):
    for f, name in ((flac, f"{tag}.flac"), (manifest_path, f"{tag}.json")):
        r = subprocess.run(["scp", "-q", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", "-o", "ServerAliveInterval=5",
                            "-o", "ServerAliveCountMax=3", str(f), f"pc:{PC_INBOX}/{name}.part"],
                           capture_output=True, text=True, timeout=300)
        if r.returncode != 0:
            return False
    ren = ("Set-Location C:\\cluster\\voice-improve\\inbox\\mic; "
           f"Move-Item -Force '{tag}.flac.part' '{tag}.flac'; Move-Item -Force '{tag}.json.part' '{tag}.json'")
    return ssh(ren, timeout=40).returncode == 0


def run_ingest():
    try:
        p = ssh(WSL, timeout=240)
        for ln in reversed(p.stdout.replace("\r", "").splitlines()):
            if ln.startswith("{") and '"results"' in ln:
                return json.loads(ln)["results"]
    except Exception:
        pass
    return None


def cache_mb():
    return sum(f.stat().st_size for f in (STATE_DIR / "out").glob("*")) / 1e6 if (STATE_DIR / "out").exists() else 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--sessions", default=str(SESSIONS))
    ap.add_argument("--dry-run", action="store_true", help="trim only, no upload")
    ap.add_argument("--max", type=int, default=MAX_PER_RUN)
    a = ap.parse_args(argv)
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    (STATE_DIR / "out").mkdir(exist_ok=True)
    lk = open(STATE_DIR / "lock", "w")
    try:
        fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return 0
    st = load_state()
    pend = finished_sessions(a.sessions, st)
    if capture_off_local():
        for d in pend:
            st["sessions"][d.name] = {"status": "dropped_capture_off", "ts": now()}
            log(ev="dropped", session=d.name, why="capture_off_mac")
        save_state(st)
        return 0
    for d in list(pend):
        if session_private(d):
            st["sessions"][d.name] = {"status": "dropped_private", "ts": now()}
            log(ev="dropped", session=d.name, why="session_private")
            pend.remove(d)
    pend = pend[: a.max]
    has_stale = any(e.get("status") == "uploaded" for e in st["sessions"].values())
    if not pend and not has_stale:
        save_state(st)
        return 0
    health = None if a.dry_run else pc_health()
    if not a.dry_run:
        if health is None:
            log(ev="offline", pending=len(pend))
            save_state(st)
            return 0
        if health.get("private"):
            for d in pend:
                st["sessions"][d.name] = {"status": "dropped_capture_off", "ts": now()}
                log(ev="dropped", session=d.name, why="capture_off_pc")
            save_state(st)
            return 0
    ready = []
    for d in pend:
        tag = d.name
        ent = st["sessions"].setdefault(tag, {"status": "pending", "attempts": 0})
        ent["attempts"] = ent.get("attempts", 0) + 1
        if ent["attempts"] > MAX_ATTEMPTS:
            ent.update(status="dropped_attempts", ts=now())
            log(ev="dropped", session=tag, why="attempts")
            continue
        out = STATE_DIR / "out"
        fl, mf = out / f"{tag}.flac", out / f"{tag}.json"
        try:
            if not (fl.exists() and mf.exists()):
                if cache_mb() > MAX_CACHE_MB:
                    ent.update(status="dropped_cache_full", ts=now())
                    log(ev="dropped", session=tag, why="cache_full")
                    continue
                man = trim_session(d / "mic.wav", fl)
                if not man["segments"]:
                    ent.update(status="no_speech", ts=now())
                    log(ev="no_speech", session=tag, secs_total=man["secs_total"])
                    continue
                man.update(session=tag, sr=SR, bytes=fl.stat().st_size, sha256=sha256(fl), made=now())
                mf.write_text(json.dumps(man))
            man = json.loads(mf.read_text())
        except Exception as e:
            log(ev="trim_error", session=tag, err=type(e).__name__)
            continue
        if a.dry_run:
            log(ev="trimmed", session=tag, bytes=man["bytes"], secs_speech=man["secs_speech"], secs_total=man["secs_total"])
            continue
        if upload(fl, mf, tag):
            ent["status"] = "uploaded"
            log(ev="uploaded", session=tag, bytes=man["bytes"] + mf.stat().st_size, secs_speech=man["secs_speech"],
                secs_total=man["secs_total"], segments=len(man["segments"]))
            ready.append(tag)
        else:
            log(ev="upload_failed", session=tag)
        save_state(st)
    if ready:
        res = run_ingest()
        if res is None:
            log(ev="ingest_unreachable", sessions=ready)
        else:
            for tag in ready:
                r = res.get(tag, {})
                s = r.get("status", "missing")
                if s in ("kept", "dropped_nonhim", "dropped_private", "no_segments_kept"):
                    st["sessions"][tag].update(status="done:" + s, ts=now(), kept=r.get("kept"), dropped=r.get("dropped"))
                    for f in ((STATE_DIR / "out" / f"{tag}.flac"), (STATE_DIR / "out" / f"{tag}.json")):
                        f.unlink(missing_ok=True)
                    log(ev="ingested", session=tag, **{k: r.get(k) for k in ("status", "kept", "dropped", "secs_kept")})
                else:
                    st["sessions"][tag]["status"] = "pending"
                    log(ev="ingest_retry", session=tag, status=s)
    stale = [t for t, e in st["sessions"].items() if e.get("status") == "uploaded" and t not in ready]
    if stale and not a.dry_run:
        res = run_ingest() or {}
        for tag in stale:
            r = res.get(tag, {})
            if r.get("status") in ("kept", "dropped_nonhim", "dropped_private", "no_segments_kept"):
                st["sessions"][tag].update(status="done:" + r["status"], ts=now())
                for f in ((STATE_DIR / "out" / f"{tag}.flac"), (STATE_DIR / "out" / f"{tag}.json")):
                    f.unlink(missing_ok=True)
    b = check_day_flag()
    log(ev="day_total", bytes=b)
    save_state(st)
    return 0


if __name__ == "__main__":
    sys.exit(main())
