#!/usr/bin/env python3
import io
import json
import pathlib
import sys

import numpy as np
import soundfile as sf

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from collector import Filter  # noqa: E402
from vi_crypto import Box, load_key  # noqa: E402

ROOT = pathlib.Path.home() / "vi" / "capture"
SESS = ROOT / "keep" / "day0" / "sessions"
VOX = pathlib.Path("/mnt/c/models/asr/eval/voxpopuli-cleaned-aa/audio")
W = 16000 * 6


def windows(path, n, voiced=0.01):
    a, sr = sf.read(str(path), dtype="float32", always_2d=True)
    a = a.mean(axis=1)
    if sr != 16000:
        from scipy.signal import resample_poly
        a = resample_poly(a, 16000, sr).astype(np.float32)
    out = []
    for i in range(0, len(a) - W, W):
        w = a[i:i + W]
        if float(np.sqrt(np.mean(w ** 2))) > voiced:
            out.append(w)
    if len(out) > n:
        idx = np.linspace(0, len(out) - 1, n).astype(int)
        out = [out[i] for i in idx]
    return out


def main():
    box = Box(load_key(create=True))
    f = Filter.__new__(Filter)
    f.box, f.root, f.ref, f.thr, f.m, f.err = box, ROOT, None, None, None, ""
    SKIP = {"s-18-59-55.flac", "s-19-02-36.flac"}
    sess = sorted(p for p in SESS.glob("*.flac") if p.name not in SKIP)
    tmpl_files, test_files = sess[:12], sess[12:]
    tmpl = [f.embed(w) for p in tmpl_files for w in windows(p, 3)]
    ref = np.mean(tmpl, axis=0)
    ref = ref / np.linalg.norm(ref)

    def sc(w):
        e = f.embed(w)
        return float(np.dot(e, ref) / np.linalg.norm(e))
    his = [w for p in test_files for w in windows(p, 6)][:20]
    stand = []
    for p in sorted(VOX.glob("*.wav")):
        ws = windows(p, 1, voiced=0.005)
        if ws:
            stand.append(ws[0])
        if len(stand) == 20:
            break
    s_his = sorted(sc(w) for w in his)
    s_std = sorted(sc(w) for w in stand)
    his_p10 = float(np.percentile(s_his, 10))
    std_max = s_std[-1]
    thr = std_max + 0.01
    lost = sum(1 for s in s_his if s < thr)
    if lost > 1:
        thr = (std_max + his_p10) / 2
        lost = sum(1 for s in s_his if s < thr)
    kept_std = sum(1 for s in s_std if s >= thr)
    box.write_file(ROOT / "keep" / "ecapa_ref.vi", (lambda b: (np.save(b, ref.astype(np.float32)), b.getvalue())[1])(io.BytesIO()))
    short = [sc(w[:48000]) for w in his]
    res = {"his_lost_3s": sum(1 for s in short if s < thr), "threshold": round(thr, 4), "n_template_windows": len(tmpl), "n_his": len(s_his), "n_standin": len(s_std),
           "his_min": round(s_his[0], 3), "his_p10": round(his_p10, 3), "his_median": round(float(np.median(s_his)), 3),
           "standin_max": round(std_max, 3), "standin_median": round(float(np.median(s_std)), 3),
           "his_lost": lost, "standin_kept": kept_std}
    (ROOT / "keep" / "ecapa_thr.json").write_text(json.dumps(res))
    print(json.dumps(res))


if __name__ == "__main__":
    main()
