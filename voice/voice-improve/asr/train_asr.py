#!/usr/bin/env python3
import argparse
import datetime as dt
import fcntl
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
VI = HERE.parent
COACH = Path("/mnt/c/cluster/prompt-coach")
ASR_DIR = COACH / "asr"
sys.path.insert(0, str(ASR_DIR))
HOME = Path.home()
SESS_DIR = HOME / "vi/capture/keep/day0/sessions"
COACH_AUDIO = COACH / "data/audio"
NOREG_ROOT = Path("/mnt/c/models/asr/eval")
TTS_PY = HOME / "tts/bin/python"
GPU_LOCK = "/mnt/c/cluster/tmp/gpu.lock"
SEC_PER_STEP = float(os.environ.get("ASR_TRAIN_SEC_PER_STEP", "8"))


def log(msg):
    print(f"[{dt.datetime.now():%H:%M:%S}] {msg}", flush=True)


def wj(p: Path, obj):
    tmp = p.with_suffix(".tmp"); tmp.write_text(json.dumps(obj, indent=1)); tmp.replace(p)


class Deadline:
    def __init__(self, iso):
        self.t = dt.datetime.fromisoformat(iso).timestamp() if iso else None

    def left(self):
        return None if self.t is None else self.t - time.time()

    def check(self, what):
        if self.t is not None and self.left() <= 0:
            raise TimeoutError(f"deadline before {what}")


def step(out: Path, name, fn):
    f = out / f"{name}.json"
    if f.exists():
        log(f"{name}: done earlier, skipped"); return json.loads(f.read_text())
    res = fn(); wj(f, res); return res


def eval_windows():
    whole, wins, ids = set(), {}, set()

    def walk(o):
        if isinstance(o, dict):
            if "src" in o and isinstance(o["src"], str) and "start" in o and "dur" in o:
                wins.setdefault(o["src"], []).append((float(o["start"]), float(o["start"]) + float(o["dur"])))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
        elif isinstance(o, str) and o.startswith("c-") and o.count("-") == 2:
            ids.add(o[2:10])
    files = list((VI / "eval/sets").glob("[!.]*.json")) + [VI / "eval/locked/MANIFEST.json"]
    for f in files:
        if f.exists() and not f.name.startswith("._"):
            try:
                walk(json.loads(f.read_text()))
            except Exception as e:  # noqa: BLE001
                log(f"warn: cannot read {f.name}: {type(e).__name__}")
    whole |= set(wins)
    return whole, wins, ids


def overlaps(sid, a, b, wins):
    return any(a < e and s < b for s, e in wins.get(sid, []))


def audio_dur(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def merge(segs, lo=3.0, hi=20.0, gap=1.0):
    out, cur = [], None
    for s in segs:
        if cur and s["start"] - cur["end"] <= gap and s["end"] - cur["start"] <= hi:
            cur = {"start": cur["start"], "end": s["end"], "text": (cur["text"] + " " + s["text"]).strip()}
            continue
        if cur and cur["end"] - cur["start"] >= lo:
            out.append(cur)
        cur = dict(s) if s["end"] - s["start"] <= hi else None
    if cur and cur["end"] - cur["start"] >= lo:
        out.append(cur)
    return out


def s_segments(out: Path, smoke, dl):
    sets = json.loads((VI / "eval/sets/day0_audio.json").read_text())
    siri = {s["id"] for s in sets["sessions"] if s.get("siri_selftest")}
    whole, wins, ids = eval_windows()
    srcs = []
    for p in sorted(SESS_DIR.glob("*.flac")):
        if p.stem in siri:
            continue
        srcs.append({"sid": p.stem, "path": str(p), "kind": "session"})
    excl_whole = 0
    for p in sorted(COACH_AUDIO.glob("*/*.opus")):
        if p.stem in whole or p.stem[-8:].lower() in ids:
            excl_whole += 1; continue
        srcs.append({"sid": p.stem, "path": str(p), "kind": "coach"})
    if smoke:
        srcs = [s for s in srcs if s["kind"] == "session"][:2]
    log(f"segments: {len(srcs)} sources ({excl_whole} coach recordings excluded as eval sources)")
    seg_dir = out / "seg"; seg_dir.mkdir(exist_ok=True)
    jin, jout = out / "_wh_in.json", out / "_wh_out.json"
    wj(jin, [{"sid": s["sid"], "path": s["path"]} for s in srcs])
    dl.check("whisper segmentation")
    r = subprocess.run([str(TTS_PY), str(HERE / "seg_whisper.py"), str(jin), str(jout)],
                       env=dict(os.environ, HF_HUB_OFFLINE="1", LD_LIBRARY_PATH=":".join(
                           [str(TTS_PY.parent.parent / f"lib/python3.12/site-packages/nvidia/{x}/lib") for x in ("cublas", "cudnn")]
                           + [os.environ.get("LD_LIBRARY_PATH", "")])),
                       capture_output=True, text=True,
                       timeout=None if dl.left() is None else max(60, dl.left()))
    if r.returncode != 0 or not jout.exists():
        raise RuntimeError(f"whisper segmentation failed: {r.stderr[-300:]}")
    print(r.stdout.strip())
    raw = json.loads(jout.read_text())
    rows, total_s, excl_overlap, nraw = [], 0.0, 0, 0
    for s in srcs:
        for g in merge(raw.get(s["sid"], [])):
            nraw += 1
            if s["kind"] == "session" and overlaps(s["sid"], g["start"], g["end"], wins):
                excl_overlap += 1; continue
            if smoke and len(rows) >= 10:
                break
            key = f"{s['sid']}_{int(g['start'] * 100):06d}"
            wav = seg_dir / f"{key}.wav"
            if not wav.exists():
                subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", f"{g['start']:.2f}", "-t",
                                f"{g['end'] - g['start']:.2f}", "-i", s["path"], "-ac", "1", "-ar", "16000", str(wav)], check=True)
            rows.append({"key": key, "audio": str(wav), "session": s["sid"], "dur": round(g["end"] - g["start"], 2),
                         "whisper": g["text"]})
            total_s += g["end"] - g["start"]
    wj(out / "segments_rows.json", rows)
    res = {"sources": len(srcs), "segments": len(rows), "minutes": round(total_s / 60, 2),
           "excluded_eval_overlap": excl_overlap, "excluded_eval_recordings": excl_whole, "candidates_before_filter": nraw}
    log(f"segments: {res['segments']} segments, {res['minutes']} min, eval-excluded {excl_overlap}+{excl_whole}")
    return res


def make_asr(adapter=None):
    import torch
    from asrlab.hfasr import HFASR
    asr = HFASR(adapter=adapter)
    tr = asr.transcribe

    def safe(wav, **kw):
        with torch.autocast("cuda", dtype=torch.bfloat16):
            return tr(wav, **kw)
    asr.transcribe = safe
    return asr


def s_pseudo(out: Path, smoke, dl):
    from asrlab import audio as A
    from asrlab.align import edit_counts
    from asrlab.textnorm import norm_words
    rows = json.loads((out / "segments_rows.json").read_text())
    asr = make_asr()
    kept, dropped, empty, edits_all = [], 0, 0, []
    for i, r in enumerate(rows):
        dl.check("pseudo-labelling")
        q = asr.transcribe(A.load(r["audio"]), language="English")
        qw, ww = norm_words(q), norm_words(r["whisper"])
        if len(qw) < 3:
            empty += 1; continue
        c = edit_counts(qw, ww)
        w = c["edits"] / max(1, c["n_ref"]); edits_all.append(w)
        if w <= 0.10:
            kept.append({"key": r["key"], "audio": r["audio"], "text": q, "session": r["session"], "dur": r["dur"]})
        else:
            dropped += 1
        if (i + 1) % 25 == 0:
            log(f"pseudo {i + 1}/{len(rows)} kept {len(kept)}")
    with open(out / "pseudo_kept.jsonl", "w") as f:
        for k in kept:
            f.write(json.dumps(k, ensure_ascii=False) + "\n")
    res = {"segments": len(rows), "kept": len(kept), "dropped": dropped, "dropped_empty": empty,
           "kept_minutes": round(sum(k["dur"] for k in kept) / 60, 2),
           "median_wer_q_vs_w": round(sorted(edits_all)[len(edits_all) // 2], 4) if edits_all else None}
    log(f"pseudo: kept {res['kept']} dropped {dropped} empty {empty}")
    del asr
    import torch; torch.cuda.empty_cache()
    return res


def s_train(out: Path, smoke, dl):
    ps = json.loads((out / "pseudo.json").read_text())
    n = ps["kept"]
    if n < 1:
        raise RuntimeError("no kept rows to train on")
    steps = 5 if smoke else min(300, max(10, math.ceil(2 * n / 4)))
    left = dl.left()
    if left is not None:
        fit = int((left - 900) / SEC_PER_STEP)
        if fit < 5:
            raise TimeoutError("not enough time before the deadline to train")
        steps = min(steps, fit)
    tdir = out / "lora"
    cmd = [sys.executable, "-m", "asrlab.train_lora", "--new", str(out / "pseudo_kept.jsonl"), "--steps", str(steps),
           "--out", str(tdir)]
    log(f"train: rows={n} steps={steps}")
    env = dict(os.environ, HF_HUB_OFFLINE="1", PYTHONPATH=str(ASR_DIR))
    t0 = time.time()
    r = subprocess.run(cmd, cwd=str(ASR_DIR), env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       timeout=None if left is None else max(60, left - 120))
    (out / "train.log").write_text(r.stdout)
    print("\n".join(l for l in r.stdout.splitlines() if l.startswith("step ")))
    tj = tdir / "train.json"
    if r.returncode != 0 and not tj.exists():
        raise RuntimeError(f"train_lora failed rc={r.returncode}: {r.stdout[-400:]}")
    t = json.loads(tj.read_text())
    res = {k: t[k] for k in ("steps", "rows_new", "loss_first", "loss_last10", "loss_fell", "keys_ok", "max_vram_gb", "secs")}
    res["wall_s"] = round(time.time() - t0, 1)
    return res


def s_eval(out: Path, smoke, dl):
    from asrlab import audio as A
    from asrlab.metrics import wer
    ds = json.loads((VI / "eval/sets/asr_noreg_voxpopuli.json").read_text())
    items = [i for i in ds["items"] if (NOREG_ROOT / i["audio"]).exists()]
    if len(items) < 5:
        raise RuntimeError("no-regression audio missing on the PC")
    items = items[:10] if smoke else items
    refs = [i["ref"] for i in items]
    wavs = [A.load(NOREG_ROOT / i["audio"]) for i in items]
    import torch

    def run(adapter):
        asr = make_asr(adapter)
        hyps = []
        for w in wavs:
            dl.check("eval")
            hyps.append(asr.transcribe(w, language="English"))
        del asr; torch.cuda.empty_cache()
        return wer(refs, hyps)
    wb = run(None)
    wl = run(str(out / "lora/adapter"))
    res = {"set": "asr_noreg_voxpopuli", "n": len(items), "wer_base": round(wb, 4), "wer_lora": round(wl, 4),
           "delta": round(wl - wb, 4), "note": "earnings22 (2 long calls) and personal held-out not scored"}
    log(f"eval: n={res['n']} base={res['wer_base']} lora={res['wer_lora']}")
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--deadline-iso")
    ap.add_argument("--smoke", action="store_true")
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    dl = Deadline(a.deadline_iso)
    lockf = None
    if os.environ.get("ASR_TRAIN_LOCKED") != "1":
        lockf = open(GPU_LOCK, "a"); log("waiting for gpu.lock"); fcntl.flock(lockf, fcntl.LOCK_EX)
    status, st = "ok", {}
    try:
        for name, fn in (("segments", s_segments), ("pseudo", s_pseudo), ("train", s_train), ("eval", s_eval)):
            dl.check(name)
            st[name] = step(out, name, lambda fn=fn: fn(out, a.smoke, dl))
        if not st["train"].get("keys_ok"):
            status = "keys_bad"
        wj(out / "eval.json", st["eval"])
    except TimeoutError as e:
        status = "deadline"; log(str(e))
    except Exception as e:  # noqa: BLE001
        status = f"error_{type(e).__name__}"; log(f"{status}: {str(e)[:300]}")
    t, e = st.get("train", {}), st.get("eval", {})
    print(f"asr_train: status={status} rows={st.get('pseudo', {}).get('kept')} steps={t.get('steps')} "
          f"wer_base={e.get('wer_base')} wer_lora={e.get('wer_lora')}")
    return 0 if status == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
