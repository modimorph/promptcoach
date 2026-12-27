import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from . import metrics

K = 16


def mats(name: str, out_dim: int, in_dim: int):
    import numpy as np
    seed = int(hashlib.sha256(name.encode()).hexdigest()[:8], 16)
    g = np.random.Generator(np.random.PCG64(seed))
    return (g.standard_normal((K, out_dim), dtype=np.float32), g.standard_normal((in_dim, K), dtype=np.float32))


def sketch(name: str, W) -> list[list[float]]:
    L, R = mats(name, W.shape[0], W.shape[1])
    return (L @ (W.astype("float32") @ R)).tolist()


def mlx_targets(keys) -> list[str]:
    return sorted({k[: -len(".weight")] for k in keys if re.match(r"^model\.layers\.\d+\.(self_attn|mlp)\.\w+_proj\.weight$", k)})


def sketch_mlx(model_dir: Path, names: list[str] | None = None) -> dict:
    import json as _j
    from . import export_mlx, safet
    r = safet.Reader(model_dir / "model.safetensors")
    gs = _j.loads((model_dir / "config.json").read_text())["quantization"]["group_size"]
    out = {}
    for t in names or mlx_targets(r.keys()):
        W = export_mlx.dequant(r.numpy(t + ".weight"), r.numpy(t + ".scales"), r.numpy(t + ".biases"), gs)
        out[t] = sketch(t, W)
    return out


def sketch_mlx_plus_adapter(model_dir: Path, adapter: Path, names: list[str], scale: float = 1.0) -> dict:
    import json as _j
    from . import export_mlx, safet
    r = safet.Reader(model_dir / "model.safetensors")
    gs = _j.loads((model_dir / "config.json").read_text())["quantization"]["group_size"]
    cfg, pairs = export_mlx.adapter_pairs(adapter)
    s = scale * cfg["lora_alpha"] / cfg["r"]
    by = {export_mlx.hf_to_mlx(m): v for m, v in pairs.items()}
    out = {}
    for t in names:
        W = export_mlx.dequant(r.numpy(t + ".weight"), r.numpy(t + ".scales"), r.numpy(t + ".biases"), gs)
        if t in by:
            ar, ab = by[t]
            W = W + s * (ar.numpy(ab["B"]).astype("float32") @ ar.numpy(ab["A"]).astype("float32"))
        out[t] = sketch(t, W)
    return out


def sketch_hf(hf_dir: Path, names: list[str], adapter: Path | None = None, scale: float = 1.0) -> dict:
    import numpy as np
    from . import safet
    files = sorted(hf_dir.glob("*.safetensors"))
    readers = [safet.Reader(f) for f in files]
    where = {k: rd for rd in readers for k in rd.keys()}
    ad = {}
    if adapter:
        cfg = json.loads((adapter / "adapter_config.json").read_text())
        s = scale * cfg["lora_alpha"] / cfg["r"]
        ar = safet.Reader(adapter / "adapter_model.safetensors")
        for k in ar.keys():
            m = re.match(r"^base_model\.model\.(.+)\.lora_([AB])\.weight$", k)
            ad.setdefault(m.group(1), {})[m.group(2)] = ar.numpy(k).astype(np.float32)
    out, missing = {}, []
    for t in names:
        hk = "model.language_model." + t[len("model."):] + ".weight"
        if hk not in where:
            alt = [k for k in where if k.endswith(t[len("model."):] + ".weight") and "audio" not in k]
            if not alt:
                missing.append(t); continue
            hk = alt[0]
        W = where[hk].numpy(hk).astype(np.float32)
        mod = hk[: -len(".weight")]
        if mod in ad:
            W = W + s * (ad[mod]["B"] @ ad[mod]["A"])
        out[t] = sketch(t, W)
    return {"sketch": out, "missing": missing, "hf_key_example": next(iter(where))}


def compare(a: dict, b: dict, tol: float = 0.01) -> dict:
    import numpy as np
    rel = {}
    for t in a:
        if t in b:
            x, y = np.array(a[t]), np.array(b[t])
            rel[t] = float(np.linalg.norm(x - y) / max(1e-12, np.linalg.norm(y)))
    worst = sorted(rel.items(), key=lambda kv: -kv[1])[:5]
    return {"n": len(rel), "missing": sorted(set(a) ^ set(b)), "max_rel": max(rel.values()) if rel else None,
            "mean_rel": sum(rel.values()) / len(rel) if rel else None, "worst": worst,
            "pass": bool(rel) and max(rel.values()) <= tol and not (set(a) ^ set(b))}


def functional(pc: dict[str, str], mac: dict[str, str], base_mac: dict[str, str] | None = None, canary: bool = False) -> dict:
    keys = sorted(set(pc) & set(mac))
    out = {"n": len(keys), "wer_pc_vs_mac": metrics.wer([pc[k] for k in keys], [mac[k] for k in keys]) if keys else None}
    out["p4_pass"] = out["wer_pc_vs_mac"] is not None and out["wer_pc_vs_mac"] <= 0.01
    if base_mac:
        kb = [k for k in keys if k in base_mac]
        out["changed_vs_base"] = sum(1 for k in kb if mac[k].strip() != base_mac[k].strip()) / max(1, len(kb))
        out["p5_pass"] = out["changed_vs_base"] >= 0.05
    if canary:
        up = lambda t: sum(c.isupper() for c in t) / max(1, sum(c.isalpha() for c in t))  # noqa: E731
        out["upper_pc"] = sum(1 for k in keys if up(pc[k]) > 0.9) / max(1, len(keys))
        out["upper_mac"] = sum(1 for k in keys if up(mac[k]) > 0.9) / max(1, len(keys))
        out["canary_pass"] = out["upper_pc"] >= 0.8 and out["upper_mac"] >= 0.8
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("sketch-mlx"); m.add_argument("model_dir"); m.add_argument("--out", required=True)
    h = sub.add_parser("sketch-hf"); h.add_argument("hf_dir"); h.add_argument("--names", required=True)
    h.add_argument("--adapter"); h.add_argument("--scale", type=float, default=1.0); h.add_argument("--out", required=True)
    c = sub.add_parser("compare"); c.add_argument("a"); c.add_argument("b"); c.add_argument("--tol", type=float, default=0.01)
    a = ap.parse_args(argv)
    if a.cmd == "sketch-mlx":
        s = sketch_mlx(Path(a.model_dir)); Path(a.out).write_text(json.dumps(s)); print(f"{len(s)} sketches -> {a.out}")
    elif a.cmd == "sketch-hf":
        names = list(json.loads(Path(a.names).read_text()))
        s = sketch_hf(Path(a.hf_dir), names, Path(a.adapter) if a.adapter else None, a.scale)
        Path(a.out).write_text(json.dumps(s["sketch"])); print(f"{len(s['sketch'])} sketches, missing {len(s['missing'])}, "
                                                             f"e.g. key {s['hf_key_example']} -> {a.out}")
    else:
        A = json.loads(Path(a.a).read_text()); B = json.loads(Path(a.b).read_text())
        r = compare(A, B, a.tol); print(json.dumps(r, indent=1)); return 0 if r["pass"] else 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
