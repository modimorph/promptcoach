#!/usr/bin/env python3
import argparse, glob, hashlib, json, os, re, shutil, signal, subprocess, sys, threading, time
from datetime import datetime, timezone

os.environ.setdefault("HF_HUB_OFFLINE", "1")
HERE = os.path.dirname(os.path.abspath(__file__))
VI = os.path.expanduser("~/vi/capture/keep/day0")
SETS = "/mnt/c/cluster/voice-improve/eval/sets"
ZREF = "/mnt/c/cluster/zref"
LOCK = "/mnt/c/cluster/tmp/gpu.lock"
TRAINER = os.path.expanduser("~/vox_ft/scripts/train_voxcpm_finetune.py")
PY = sys.executable
SIRI = {"s-17-46-04", "s-17-46-44", "s-18-45-25", "s-19-03-11", "s-19-04-05"}
SR = 16000
VAL_FRAC = 0.15
XCORR_THR = 0.5
MARGIN_S = 1.0


def now():
    return datetime.now(timezone.utc).astimezone().strftime("%H:%M:%S")


def log(*a):
    print(f"[{now()}]", *a, flush=True)


def jdump(p, obj):
    tmp = p + ".tmp"
    json.dump(obj, open(tmp, "w"), indent=1)
    os.replace(tmp, p)


def vram_monitor():
    class M:
        peak = 0
        base = None
        stop = False
    m = M()

    def run():
        while not m.stop:
            try:
                v = int(subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                                                text=True).split()[0])
                if m.base is None:
                    m.base = v
                m.peak = max(m.peak, v)
            except Exception:
                pass
            time.sleep(1)
    t = threading.Thread(target=run, daemon=True)
    t.start()
    m.thread = t
    return m


def excluded_audio():
    ids = set()
    d = json.load(open(f"{SETS}/day0_audio.json"))
    ids |= set(d["gate_clips"]) | set(d["locked_clips"])
    try:
        ids |= {c["id"] for c in json.load(open(f"{SETS}/tts_gate.json"))["clips"]}
    except Exception:
        pass
    paths = []
    for i in sorted(ids):
        for sub in ("gate", "locked"):
            p = f"{VI}/{sub}/{i}.flac"
            if os.path.exists(p):
                paths.append(p)
                break
        else:
            raise SystemExit(f"excluded clip audio missing: {i}")
    for sub in ("gate", "locked"):
        for p in glob.glob(f"{VI}/{sub}/*.flac"):
            if p not in paths:
                paths.append(p)
    paths += sorted(glob.glob(f"{ZREF}/*.wav"))
    return paths, len(ids)


def load16(p):
    import numpy as np, soundfile as sf, torch, torchaudio
    x, sr = sf.read(p, dtype="float32")
    if x.ndim > 1:
        x = x.mean(1)
    if sr != SR:
        x = torchaudio.functional.resample(torch.tensor(x), sr, SR).numpy()
    return np.ascontiguousarray(x)


def find_overlaps(sess, excl_paths):
    import numpy as np
    from scipy.signal import fftconvolve
    ex = [load16(p) for p in excl_paths]
    ov = {s: [] for s in sess}
    mx = {s: 0.0 for s in sess}
    for s, x in sess.items():
        c2 = np.concatenate([[0.0], np.cumsum(x.astype(np.float64) ** 2)])
        for e in ex:
            n = len(e)
            if n < 8000 or len(x) < n:
                continue
            en = float(np.sqrt((e.astype(np.float64) ** 2).sum())) + 1e-9
            cc = fftconvolve(x, e[::-1], mode="valid")
            loc = np.sqrt(np.maximum(c2[n:] - c2[:-n], 1e-9))
            r = np.abs(cc) / (en * loc)
            k = int(r.argmax())
            mx[s] = max(mx[s], float(r[k]))
            if r[k] >= XCORR_THR:
                ov[s].append((k / SR - MARGIN_S, (k + n) / SR + MARGIN_S))
    return ov, mx


def merge_segments(segs):
    cur, merged = None, []
    for s, e, t in segs:
        if cur and (e - cur[0] > 20 or (cur[1] - cur[0] >= 3 and cur[2].rstrip()[-1:] in ".?!")):
            merged.append(cur)
            cur = None
        cur = (cur[0], e, cur[2] + " " + t) if cur else (s, e, t)
    if cur:
        merged.append(cur)
    return merged


def bucket(i):
    return int(hashlib.sha256(f"tts-split-v1:{i}".encode()).hexdigest()[:8], 16) / 2 ** 32


def worker_prep(a):
    import numpy as np, soundfile as sf, random
    out = a.out
    os.makedirs(f"{out}/clips", exist_ok=True)
    os.makedirs(f"{out}/whisper", exist_ok=True)
    files = sorted(glob.glob(f"{VI}/sessions/s-*.flac"))
    sids = [os.path.basename(p)[:-5] for p in files]
    keep = [(s, p) for s, p in zip(sids, files) if s not in SIRI]
    if a.smoke:
        keep = sorted(keep, key=lambda sp: -sf.info(sp[1]).duration)[:2]
    log(f"prep: {len(sids)} sessions, {len(sids) - len([k for k in keep])} dropped (siri/smoke), {len(keep)} used")
    sess = {s: load16(p) for s, p in keep}
    excl, nids = excluded_audio()
    ov, mx = find_overlaps(sess, excl)
    log(f"prep: overlap check vs {len(excl)} excluded audios ({nids} ids): sessions with hit="
        f"{sum(1 for s in ov if ov[s])}, max corr={max(mx.values()):.3f}")
    todo = [s for s in sess if not os.path.exists(f"{out}/whisper/{s}.json")]
    if todo:
        from faster_whisper import WhisperModel
        m = WhisperModel("deepdml/faster-whisper-large-v3-turbo-ct2", device="cuda", compute_type="float16")
        for s in todo:
            segs, _ = m.transcribe(sess[s], language="en", vad_filter=True)
            jdump(f"{out}/whisper/{s}.json", [(x.start, x.end, x.text.strip()) for x in segs])
        del m
        import gc, torch
        gc.collect()
        torch.cuda.empty_cache()
    clips = {}
    dropped_overlap = 0
    for s in sess:
        segs = [tuple(x) for x in json.load(open(f"{out}/whisper/{s}.json"))]
        rows = []
        for k, (st, en, t) in enumerate(merge_segments(segs)):
            if en - st < 3.0 or not t:
                continue
            if any(st < b and en > a_ for a_, b in ov[s]):
                dropped_overlap += 1
                continue
            a0, a1 = max(0, int((st - 0.1) * SR)), int((en + 0.15) * SR)
            x = sess[s][a0:a1]
            f = f"{out}/clips/{s}_{k:02d}.wav"
            sf.write(f, x, SR, subtype="PCM_16")
            rows.append(dict(audio=f, text=t, duration=round(len(x) / SR, 2)))
        clips[s] = rows
    dur = {s: sum(r["duration"] for r in rows) for s, rows in clips.items()}
    order = sorted([s for s in clips if dur[s] > 0], key=lambda s: (bucket(s), s))
    tot = sum(dur.values())
    val_s = []
    if a.smoke:
        tr_s = [order[0]]
        val_s = [order[1]] if len(order) > 1 else []
        if not val_s:
            raise SystemExit("smoke: need 2 sessions with speech")
    else:
        for s in order:
            if sum(dur[v] for v in val_s) < VAL_FRAC * tot:
                val_s.append(s)
        tr_s = [s for s in order if s not in val_s]
    rows = {"train": [r for s in tr_s for r in clips[s]], "val": [r for s in val_s for r in clips[s]]}
    random.seed(7)
    for r in rows["train"]:
        if random.random() < 0.4 and len(rows["train"]) > 1:
            r["ref_audio"] = random.choice([q["audio"] for q in rows["train"] if q["audio"] != r["audio"]])
    for sp, rr in rows.items():
        open(f"{out}/{sp}.jsonl", "w").write("".join(json.dumps(r) + "\n" for r in rr))
    mins = {sp: round(sum(r["duration"] for r in rr) / 60, 2) for sp, rr in rows.items()}
    log(f"prep: clips train={len(rows['train'])} ({mins['train']} min) val={len(rows['val'])} ({mins['val']} min); "
        f"sessions train={len(tr_s)} val={len(val_s)}; segments dropped for overlap={dropped_overlap}")
    vb = os.path.join(os.path.dirname(PY), "voxcpm")
    v = subprocess.run([vb, "validate", "--manifest", f"{out}/train.jsonl"], capture_output=True, text=True)
    log(f"prep: voxcpm validate rc={v.returncode}")
    if v.returncode != 0:
        print(re.sub(r"\"text\"[^,}]*", "\"text\":<hidden>", (v.stdout + v.stderr)[-600:]))
        raise SystemExit("voxcpm validate failed")
    if not rows["train"] or not rows["val"]:
        raise SystemExit("prep: empty train or val")
    jdump(f"{out}/prep.json", dict(status="ok", clips_train=len(rows["train"]), clips_val=len(rows["val"]),
                                    min_train=mins["train"], min_val=mins["val"], sessions_train=len(tr_s),
                                    sessions_val=len(val_s), overlap_segments_dropped=dropped_overlap,
                                    overlap_max_corr=round(max(mx.values()), 4),
                                    excluded_audios=len(excl), validate_rc=v.returncode))


def model_dir():
    from huggingface_hub import snapshot_download
    return snapshot_download("openbmb/VoxCPM2")


def write_cfg(a, bs, accum, path):
    import yaml
    n = 5 if a.smoke else a.steps
    cfg = dict(pretrained_path=model_dir(), train_manifest=f"{a.out}/train.jsonl", val_manifest=f"{a.out}/val.jsonl",
               sample_rate=16000, out_sample_rate=48000, batch_size=bs, grad_accum_steps=accum, num_workers=2,
               preprocessing_num_workers=4, num_iters=n, max_steps=n, learning_rate=1e-4, weight_decay=0.01,
               warmup_steps=1 if a.smoke else 50, max_batch_tokens=8192, log_interval=1 if a.smoke else 10,
               valid_interval=5 if a.smoke else 100, save_interval=5 if a.smoke else 100,
               save_path=f"{a.out}/ckpt", tensorboard=f"{a.out}/tb",
               lambdas={"loss/diff": 1.0, "loss/stop": 1.0},
               lora=dict(enable_lm=True, enable_dit=True, enable_proj=False, r=32, alpha=32, dropout=0.0))
    yaml.safe_dump(cfg, open(path, "w"))
    return n


def ckpt_step(out):
    p = f"{out}/ckpt/latest/training_state.json"
    try:
        return int(json.load(open(p)).get("step", 0))
    except Exception:
        return 0


def worker_train(a):
    out = a.out
    deadline = datetime.fromisoformat(a.deadline_iso).timestamp() if a.deadline_iso else None
    if deadline:
        deadline -= 60 * float(os.environ.get("TTS_EVAL_RESERVE_MIN", "20"))
    if deadline and time.time() >= deadline:
        jdump(f"{out}/train.json", dict(status="skipped_deadline", steps=ckpt_step(out)))
        return
    mon = vram_monitor()
    bs = a.batch_size
    status, rc, t0 = "failed", -1, time.time()
    while bs >= 1:
        accum = max(1, a.eff_batch // bs)
        cfgp = f"{out}/train_cfg.yaml"
        n = write_cfg(a, bs, accum, cfgp)
        log(f"train: batch_size={bs} accum={accum} num_iters={n} resume_step={ckpt_step(out)}")
        src = open(TRAINER).read()
        src = src.replace("from voxcpm.core import resolve_model_path",
                          "try:\n    from voxcpm.core import resolve_model_path\nexcept ImportError:\n    def resolve_model_path(p):\n        return p")
        src = src.replace(", seed=42", "")
        tp = f"{out}/trainer_patched.py"
        open(tp, "w").write(src)
        logf = open(f"{out}/train.log", "ab")
        env = dict(os.environ, PYTHONUNBUFFERED="1")
        pr = subprocess.Popen([PY, tp, "--config_path", cfgp], cwd=os.path.expanduser("~/vox_ft"),
                              stdout=logf, stderr=subprocess.STDOUT, env=env)
        timed_out = False
        while pr.poll() is None:
            if deadline and time.time() >= deadline and not timed_out:
                log("train: deadline reached, SIGTERM (trainer saves a checkpoint)")
                pr.send_signal(signal.SIGTERM)
                timed_out = True
            time.sleep(2)
        rc = pr.returncode
        logf.close()
        tail = open(f"{out}/train.log", "rb").read()[-6000:].decode("utf8", "ignore")
        if timed_out:
            status = "deadline"
            break
        if rc == 0:
            status = "ok"
            break
        if "out of memory" in tail.lower() and bs > 1:
            bs //= 2
            log(f"train: OOM, retry with batch_size={bs}")
            continue
        break
    mon.stop = True
    step = ckpt_step(out)
    have = os.path.exists(f"{out}/ckpt/latest/lora_weights.safetensors") or os.path.exists(f"{out}/ckpt/latest/lora_weights.ckpt")
    if status in ("ok", "deadline") and not have:
        status = "failed_no_ckpt"
    losses = re.findall(r"loss/diff[^0-9\-]*([0-9.]+)", open(f"{out}/train.log", "rb").read().decode("utf8", "ignore"))
    peak_delta = (mon.peak - mon.base) if mon.base is not None else 0
    jdump(f"{out}/train.json" if status in ("ok", "deadline") else f"{out}/train_failed.json", dict(status=status, rc=rc, steps=step, batch_size=bs, grad_accum=accum,
                                    minutes=round((time.time() - t0) / 60, 2), peak_vram_used_mb=mon.peak,
                                    base_vram_used_mb=mon.base, peak_vram_delta_mb=peak_delta,
                                    last_loss_diff=losses[-1] if losses else None))
    log(f"train: status={status} steps={step} peak_used={mon.peak} MiB (delta {peak_delta})")
    if status not in ("ok", "deadline") and status != "skipped_deadline":
        raise SystemExit(f"train {status}")


def worker_eval(a):
    import numpy as np, soundfile as sf, torch, torchaudio, gc
    from speechbrain.inference.speaker import EncoderClassifier
    from voxcpm import VoxCPM
    from voxcpm.model.voxcpm2 import LoRAConfig
    LCFG = LoRAConfig(enable_lm=True, enable_dit=True, enable_proj=False, r=32, alpha=32, dropout=0.0)
    out = a.out
    mon = vram_monitor()
    n_eval = 3 if a.smoke else 8
    val = [json.loads(l) for l in open(f"{out}/val.jsonl")]
    train = [json.loads(l) for l in open(f"{out}/train.jsonl")]
    val_sel = sorted(val, key=lambda r: hashlib.sha256(r["audio"].encode()).hexdigest())[:n_eval]
    c = EncoderClassifier.from_hparams(source="speechbrain/spkrec-ecapa-voxceleb",
                                       savedir=os.path.expanduser("~/.cache/sb_ecapa"), run_opts={"device": "cpu"})

    def emb(x, sr):
        t = torchaudio.functional.resample(torch.tensor(np.asarray(x, dtype="float32")), sr, SR)
        return torch.nn.functional.normalize(c.encode_batch(t[None]).squeeze(), dim=0)

    real = [emb(load16(r["audio"]), SR) for r in val]
    ref = sorted(train, key=lambda r: -r["duration"])[0]["audio"]
    md = model_dir()
    lora = f"{out}/ckpt/latest"
    res = {}
    for name, lp in (("base", None), ("lora", lora)):
        m = VoxCPM.from_pretrained(md, load_denoiser=False, lora_weights_path=lp, lora_config=LCFG) if lp else \
            VoxCPM.from_pretrained(md, load_denoiser=False)
        sr = m.tts_model.sample_rate
        sc = []
        for i, r in enumerate(val_sel):
            t = r["text"][:220]
            kw = dict(text=t, cfg_value=2.0, inference_timesteps=10)
            if lp is None:
                kw["reference_wav_path"] = ref
            w = m.generate(**kw)
            sf.write(f"{out}/eval_{name}_{i}.wav", w, sr)
            e = emb(w, sr)
            sc.append(float(np.mean([float(e @ h) for h in real])))
        res[name] = round(float(np.mean(sc)), 4)
        res[name + "_per_clip"] = [round(x, 4) for x in sc]
        log(f"eval: {name} ecapa={res[name]}")
        del m
        gc.collect()
        torch.cuda.empty_cache()
    mon.stop = True
    res.update(n_eval=len(val_sel), n_val_real=len(real), ckpt_step=ckpt_step(out), peak_vram_used_mb=mon.peak,
               base_vram_used_mb=mon.base, peak_vram_delta_mb=(mon.peak - mon.base) if mon.base is not None else 0,
               note="ECAPA cosine, generated (val texts) vs mean over real val clips; base uses a train clip as reference")
    jdump(f"{out}/eval.json", res)


def run_step(a, name):
    if os.path.exists(f"{a.out}/{name}.json"):
        log(f"{name}: done earlier, skipped")
        return
    pre = [] if os.environ.get("TTS_TRAIN_LOCKED") == "1" else ["flock", "-w", "7200", LOCK]
    cmd = pre + [PY, os.path.abspath(__file__), "--worker", name, "--out", a.out,
           "--steps", str(a.steps), "--batch-size", str(a.batch_size), "--eff-batch", str(a.eff_batch)]
    if a.deadline_iso:
        cmd += ["--deadline-iso", a.deadline_iso]
    if a.smoke:
        cmd.append("--smoke")
    log(f"{name}: start (under {LOCK})")
    t = time.time()
    rc = subprocess.run(cmd).returncode
    log(f"{name}: rc={rc} in {time.time() - t:.0f}s")
    if rc != 0 or not os.path.exists(f"{a.out}/{name}.json"):
        raise SystemExit(f"step {name} failed rc={rc}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--deadline-iso")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--steps", type=int, default=300)
    ap.add_argument("--batch-size", type=int, default=4)
    ap.add_argument("--eff-batch", type=int, default=16)
    ap.add_argument("--worker")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    if a.worker:
        {"prep": worker_prep, "train": worker_train, "eval": worker_eval}[a.worker](a)
        return 0
    status = "failed"
    try:
        for s in ("prep", "train", "eval"):
            run_step(a, s)
        tr = json.load(open(f"{a.out}/train.json"))
        if tr["status"] not in ("ok", "deadline"):
            raise SystemExit(f"train status {tr['status']}")
        status = "ok" if tr["status"] == "ok" else "ok_deadline"
    except SystemExit as e:
        log(f"stopped: {e}")
    pj = json.load(open(f"{a.out}/prep.json")) if os.path.exists(f"{a.out}/prep.json") else {}
    tj = json.load(open(f"{a.out}/train.json")) if os.path.exists(f"{a.out}/train.json") else {}
    ej = json.load(open(f"{a.out}/eval.json")) if os.path.exists(f"{a.out}/eval.json") else {}
    peak = max(tj.get("peak_vram_delta_mb", 0), ej.get("peak_vram_delta_mb", 0))
    good = status.startswith("ok") and bool(ej) and os.path.exists(f"{a.out}/ckpt/latest")
    print(f"tts_train: status={status if good else 'failed:' + status} clips_train={pj.get('clips_train')} "
          f"min_train={pj.get('min_train')} steps={tj.get('steps')} ecapa_base={ej.get('base')} "
          f"ecapa_lora={ej.get('lora')} peak_vram_mb={peak}")
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
