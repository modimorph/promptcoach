import argparse
import glob
import json
import os
import re
import shutil
import sys
from pathlib import Path

from . import safet

BASE_GLOB = "~/.cache/huggingface/hub/models--mlx-community--Qwen3-ASR-1.7B-8bit/snapshots/*"
KEY = re.compile(r"^base_model\.model\.(.+)\.lora_([AB])\.weight$")


def base_dir() -> Path:
    c = sorted(glob.glob(os.path.expanduser(BASE_GLOB)))
    if not c:
        raise SystemExit("MLX base model not found in the HF cache")
    return Path(c[-1])


def hf_to_mlx(module: str) -> str:
    m = module
    for a, b in (("model.language_model.", "model."), ("thinker.model.", "model.")):
        if m.startswith(a):
            return b + m[len(a):]
    return m


def adapter_pairs(adapter: Path) -> tuple[dict, dict]:
    cfg = json.loads((adapter / "adapter_config.json").read_text())
    r = safet.Reader(adapter / "adapter_model.safetensors")
    pairs = {}
    for k in r.keys():
        m = KEY.match(k)
        if not m:
            raise SystemExit(f"P1 fail: unexpected adapter key {k}")
        pairs.setdefault(m.group(1), {})[m.group(2)] = k
    return cfg, {mod: (r, ab) for mod, ab in pairs.items()}


def bf16_round(a):
    import numpy as np
    return np.frombuffer(safet.bf16_bytes(a), dtype=np.uint16).astype(np.uint32).__lshift__(16).view(np.float32).reshape(a.shape)


def dequant(q_u32, s, b, gs: int):
    import numpy as np
    q = q_u32.view(np.uint8).reshape(q_u32.shape[0], -1).astype(np.float32)
    o, n = q.shape
    return (q.reshape(o, n // gs, gs) * s[:, :, None] + b[:, :, None]).reshape(o, n)


def quantize(W, gs: int):
    import numpy as np
    o, n = W.shape
    g = W.reshape(o, n // gs, gs).astype(np.float32)
    lo, hi = g.min(-1), g.max(-1)
    mask = np.abs(lo) > np.abs(hi)
    sc = np.maximum((hi - lo) / 255.0, 1e-7)
    sc = np.where(mask, sc, -sc)
    edge = np.where(mask, lo, hi)
    q0 = np.rint(edge / sc)
    sc = np.where(q0 != 0, edge / np.where(q0 == 0, 1, q0), sc)
    bi = np.where(q0 == 0, 0.0, edge).astype(np.float32)
    s, b = bf16_round(sc.astype(np.float32)), bf16_round(bi)
    q = np.clip(np.rint((g - b[:, :, None]) / s[:, :, None]), 0, 255).astype(np.uint8).reshape(o, n)
    return q.view(np.uint32), s, b


def merge(adapter: Path, out: Path, scale: float = 1.0, base: Path | None = None, min_free_gb: float = 4.0) -> dict:
    import numpy as np
    base = base or base_dir()
    src = safet.Reader(base / "model.safetensors")
    q = json.loads((base / "config.json").read_text())["quantization"]
    gs, bits = q["group_size"], q["bits"]
    cfg, pairs = adapter_pairs(adapter)
    s = scale * cfg["lora_alpha"] / cfg["r"]
    unmapped = [m for m in pairs if hf_to_mlx(m) + ".weight" not in src.header]
    if unmapped:
        raise SystemExit(f"P1 fail: {len(unmapped)} unmapped adapter modules, e.g. {unmapped[:3]}")
    free = shutil.disk_usage(out.parent if out.parent.exists() else Path.home()).free / 2**30
    if free < min_free_gb:
        raise SystemExit(f"disk: {free:.1f} GB free < {min_free_gb} GB")
    replace, deltas = {}, []
    for mod, (r, ab) in sorted(pairs.items()):
        t = hf_to_mlx(mod)
        A = r.numpy(ab["A"]).astype(np.float32)
        B = r.numpy(ab["B"]).astype(np.float32)
        if bits != 8 or src.header[t + ".scales"]["dtype"] != "BF16":
            raise SystemExit(f"unsupported quantisation for {t}: bits {bits}, scales {src.header[t + '.scales']['dtype']}")
        W = dequant(src.numpy(t + ".weight"), src.numpy(t + ".scales"), src.numpy(t + ".biases"), gs)
        D = s * (B @ A)
        if D.shape != W.shape:
            raise SystemExit(f"shape mismatch {t}: W {W.shape} vs delta {D.shape}")
        if not np.any(D):
            deltas.append(0.0); continue
        nq, ns, nb = quantize(W + D, gs)
        deltas.append(float(np.linalg.norm(D) / np.linalg.norm(W)))
        replace[t + ".weight"] = ("U32", list(nq.shape), nq.tobytes())
        replace[t + ".scales"] = ("BF16", list(ns.shape), safet.bf16_bytes(ns))
        replace[t + ".biases"] = ("BF16", list(nb.shape), safet.bf16_bytes(nb))
    out.mkdir(parents=True, exist_ok=True)
    for f in base.iterdir():
        if f.name in ("model.safetensors",) or f.name.startswith("."):
            continue
        dst = out / f.name
        if not dst.exists():
            try:
                os.link(f.resolve(), dst)
            except OSError:
                shutil.copy2(f.resolve(), dst)
    safet.write(out / "model.safetensors", src, replace)
    info = {"adapter": str(adapter), "base": str(base), "scale": scale, "lora_scale": s, "modules": len(pairs),
            "unmapped": 0, "rel_delta_mean": float(np.mean(deltas)), "rel_delta_max": float(np.max(deltas))}
    (out / "merge.json").write_text(json.dumps(info, indent=1))
    return info


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapter", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--base")
    a = ap.parse_args(argv)
    info = merge(Path(a.adapter), Path(a.out), a.scale, Path(a.base) if a.base else None)
    print(json.dumps(info, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
