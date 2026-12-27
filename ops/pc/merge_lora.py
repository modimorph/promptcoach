#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import shutil
import sys
from pathlib import Path


def lora_pairs(adapter_sd: dict) -> tuple[dict, list[str]]:
    pairs, other = {}, []
    for k, v in adapter_sd.items():
        if ".lora_A." in k or ".lora_B." in k:
            side = "A" if ".lora_A." in k else "B"
            path = k.split(".lora_" + side + ".")[0]
            path = path[len("base_model.model."):] if path.startswith("base_model.model.") else path
            pairs.setdefault(path, {})[side] = v
        else:
            other.append(k)
    bad = [p for p, d in pairs.items() if set(d) != {"A", "B"}]
    if bad:
        raise ValueError(f"unpaired LoRA tensors: {bad[:3]}")
    return {p: (d["A"], d["B"]) for p, d in pairs.items()}, other


def base_key_for(path: str, base_keys: set) -> str | None:
    cands = [path + ".weight"]
    if path.startswith("model.layers."):
        cands.append("model.language_model." + path[len("model."):] + ".weight")
    if path.startswith("model.language_model."):
        cands.append("model." + path[len("model.language_model."):] + ".weight")
    for c in cands:
        if c in base_keys:
            return c
    return None


def scale_of(cfg: dict) -> float:
    r, alpha = float(cfg["r"]), float(cfg.get("lora_alpha", cfg["r"]))
    return alpha / math.sqrt(r) if cfg.get("use_rslora") else alpha / r


def check_config(cfg: dict) -> str | None:
    if cfg.get("use_dora"):
        return "DoRA adapter: merge not supported here"
    if cfg.get("rank_pattern") or cfg.get("alpha_pattern"):
        return "rank_pattern/alpha_pattern set: per-module scale not supported here"
    if cfg.get("fan_in_fan_out"):
        return "fan_in_fan_out adapter: not supported here"
    return None


def merge(base: Path, adapter: Path, out: Path, skip: tuple[str, ...] = ("mtp.", "model.visual.")) -> dict:
    import torch
    from safetensors import safe_open
    from safetensors.torch import load_file, save_file

    cfg = json.loads((adapter / "adapter_config.json").read_text())
    why = check_config(cfg)
    if why:
        raise NotImplementedError(why)
    if cfg.get("modules_to_save"):
        raise NotImplementedError(f"modules_to_save={cfg['modules_to_save']}: full weights in the adapter, not supported here")
    s = scale_of(cfg)
    asd = load_file(str(adapter / "adapter_model.safetensors"))
    pairs, other = lora_pairs(asd)
    if other:
        raise NotImplementedError(f"non-LoRA tensors in adapter: {other[:3]}")

    shards = sorted(base.glob("*.safetensors"))
    key_to_shard = {}
    for sh in shards:
        with safe_open(str(sh), "pt") as f:
            for k in f.keys():
                key_to_shard[k] = sh.name
    plan, skipped, missing = {}, [], []
    for p, (a, b) in pairs.items():
        if p.startswith(skip) or p.replace("model.", "", 1).startswith(skip):
            skipped.append(p)
            continue
        bk = base_key_for(p, set(key_to_shard))
        if bk is None:
            missing.append(p)
            continue
        plan.setdefault(key_to_shard[bk], []).append((bk, a, b))
    if missing:
        raise KeyError(f"{len(missing)} LoRA modules have no base weight, e.g. {missing[:3]}")

    out.mkdir(parents=True, exist_ok=True)
    for f in base.iterdir():
        if f.is_file() and f.suffix != ".safetensors":
            shutil.copy2(f, out / f.name)
    merged = 0
    max_delta = 0.0
    for sh in shards:
        sd = load_file(str(sh))
        for bk, a, b in plan.get(sh.name, []):
            w = sd[bk]
            delta = (b.float() @ a.float()) * s
            if tuple(delta.shape) != tuple(w.shape):
                raise ValueError(f"shape mismatch {bk}: weight {tuple(w.shape)} vs B@A {tuple(delta.shape)}")
            sd[bk] = (w.float() + delta).to(w.dtype).contiguous()
            max_delta = max(max_delta, float(delta.abs().max()))
            merged += 1
        save_file(sd, str(out / sh.name), metadata={"format": "pt"})
        del sd
    rep = {"merged_modules": merged, "skipped_modules": len(skipped), "scale": s, "rank": cfg["r"], "max_abs_delta": max_delta,
           "shards": [x.name for x in shards]}
    (out / "merge_report.json").write_text(json.dumps(rep, indent=1))
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, type=Path)
    ap.add_argument("--adapter", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--skip", default="mtp.,model.visual.")
    a = ap.parse_args(argv)
    try:
        rep = merge(a.base, a.adapter, a.out, tuple(x for x in a.skip.split(",") if x))
    except NotImplementedError as e:
        print(f"MERGE unsupported: {e}")
        return 2
    except KeyError as e:
        print(f"MERGE missing base weight: {e}")
        return 3
    print("MERGE ok " + json.dumps(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
