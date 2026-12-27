#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

MODELS = {
    "qwen3-0.6b": dict(hidden=1024, inter=3072, layers=28, hq=16, hkv=8, d=128, vocab=151936, tied=True),
    "qwen3-1.7b": dict(hidden=2048, inter=6144, layers=28, hq=16, hkv=8, d=128, vocab=151936, tied=True),
    "qwen3-4b": dict(hidden=2560, inter=9728, layers=36, hq=32, hkv=8, d=128, vocab=151936, tied=True),
    "qwen3-8b": dict(hidden=4096, inter=12288, layers=36, hq=32, hkv=8, d=128, vocab=151936, tied=False),
}
QUANT_BPW = {"Q4_K_M": (4.85, 6.5625), "Q8_0": (8.5, 8.5), "BF16": (16.0, 16.0), "FP8": (8.0 + 0.03, 16.0)}

KERNELS_PER_LAYER = 20
KERNELS_PER_GDN_LAYER = 30
KERNELS_TAIL = 4
GRAPH_US, EAGER_US_FALLBACK = 2.0, 8.18
LORA_KERNELS_PER_PROJ = 3


def load_chipcast(root: Path):
    sys.path.insert(0, str(root / "src"))
    from chipcast.cards import load_card
    from chipcast.predictors.spec_roofline import roofline_ms
    from chipcast.schema import Workload

    card = load_card(root / "cards" / "rtx4090.yaml")
    launch_us = EAGER_US_FALLBACK
    run = root / "runs" / "rtx4090-20261118a" / "measurements.jsonl"
    if run.exists():
        for line in run.read_text().splitlines():
            r = json.loads(line)
            if r.get("workload_id") == "launch.empty":
                launch_us = float(r["value"]) * 1000.0
    return card, roofline_ms, Workload, launch_us


def layer_kinds(m: dict) -> list[str]:
    return m.get("layer_types") or ["full_attention"] * m["layers"]


def shapes(m: dict, kind: str = "full_attention") -> list[tuple[int, int]]:
    h, i = m["hidden"], m["inter"]
    mlp = [(i, h), (i, h), (h, i)]
    if kind == "linear_attention":
        nk, dk, nv, dv = m["lin_nk"], m["lin_dk"], m["lin_nv"], m["lin_dv"]
        return [(2 * nk * dk + nv * dv, h), (nv * dv, h), (nv, h), (nv, h), (h, nv * dv)] + mlp
    q, kv = m["hq"] * m["d"], m["hkv"] * m["d"]
    qn = 2 * q if m.get("gate") else q
    return [(qn, h), (kv, h), (kv, h), (h, q)] + mlp


def kernels_per_layer(kind: str) -> int:
    return KERNELS_PER_GDN_LAYER if kind == "linear_attention" else KERNELS_PER_LAYER


def from_hf_config(path: Path) -> dict:
    c = json.loads(path.read_text())
    t = c.get("text_config", c)
    m = dict(hidden=t["hidden_size"], inter=t["intermediate_size"], layers=t["num_hidden_layers"],
             hq=t["num_attention_heads"], hkv=t["num_key_value_heads"],
             d=t.get("head_dim") or t["hidden_size"] // t["num_attention_heads"],
             vocab=t["vocab_size"], tied=bool(t.get("tie_word_embeddings", c.get("tie_word_embeddings", False))),
             gate=bool(t.get("attn_output_gate", False)))
    if t.get("layer_types"):
        m.update(layer_types=t["layer_types"], lin_nk=t["linear_num_key_heads"], lin_dk=t["linear_key_head_dim"],
                 lin_nv=t["linear_num_value_heads"], lin_dv=t["linear_value_head_dim"])
    return m


def token_bytes(m: dict, quant: str, kv_len: int) -> tuple[float, float]:
    bpw, out_bpw = QUANT_BPW[quant]
    kinds = layer_kinds(m)
    w = sum(sum(n * k for n, k in shapes(m, kd)) for kd in kinds) * bpw / 8 + m["vocab"] * m["hidden"] * out_bpw / 8
    n_full = sum(1 for kd in kinds if kd != "linear_attention")
    n_lin = len(kinds) - n_full
    kv = n_full * 2 * m["hkv"] * m["d"] * kv_len * 2
    if n_lin:
        kv += n_lin * 2 * m["lin_nv"] * m["lin_dk"] * m["lin_dv"] * 4
    return w, kv


def p0_spec_ms(m, quant, kv_len, card, roofline_ms, Workload) -> float:
    bpw, out_bpw = QUANT_BPW[quant]
    tot = 0.0

    def gemv(n, k, scale):
        w = Workload.model_validate({"workload_id": f"g{n}x{k}", "suite": "coach", "kind": "gemv",
                                     "class": "transferable", "dtype": "bf16",
                                     "params": {"m": 1, "n": n, "k": k}})
        return roofline_ms(w, card) * scale

    kinds = layer_kinds(m)
    for kd in kinds:
        for n, k in shapes(m, kd):
            tot += gemv(n, k, bpw / 16)
    tot += gemv(m["vocab"], m["hidden"], out_bpw / 16)
    att = Workload.model_validate({"workload_id": "a", "suite": "coach", "kind": "attn_decode",
                                   "class": "transferable", "dtype": "bf16",
                                   "params": {"batch": 1, "kv_len": kv_len, "heads_q": m["hq"],
                                              "heads_kv": m["hkv"], "head_dim": m["d"]}})
    n_full = sum(1 for kd in kinds if kd != "linear_attention")
    tot += n_full * roofline_ms(att, card)
    _, kvb = token_bytes(m, quant, kv_len)
    att_b = n_full * 2 * m["hkv"] * m["d"] * kv_len * 2
    tot += max(0.0, kvb - att_b) / (card.mem_bandwidth_gb_s.value * 1e9) * 1e3
    return tot


def per_token(m, quant, kv_len, card, rl, W, launch_us, lora_rank=0, merged=True):
    bw_meas = card.mem_bandwidth_gb_s.measured.value if card.mem_bandwidth_gb_s.measured else 918.6
    w, kv = token_bytes(m, quant, kv_len)
    kinds = layer_kinds(m)
    kernels = sum(kernels_per_layer(kd) for kd in kinds) + KERNELS_TAIL
    if lora_rank and not merged:
        w += sum(sum(lora_rank * (n + k) * 2 for n, k in shapes(m, kd)) for kd in kinds)
        kernels += sum(len(shapes(m, kd)) for kd in kinds) * LORA_KERNELS_PER_PROJ
    p0 = p0_spec_ms(m, quant, kv_len, card, rl, W)
    p1 = (w + kv) / (bw_meas * 1e9) * 1e3
    return dict(P0_spec=p0, P1_meas=p1, P2_graph=p1 + kernels * GRAPH_US / 1e3,
                P2_eager=p1 + kernels * launch_us / 1e3, kernels=kernels, weight_mb=w / 1e6)


def prefill_ms(m, quant, n_tok, card) -> float:
    params = sum(sum(n * k for n, k in shapes(m, kd)) for kd in layer_kinds(m)) + m["vocab"] * m["hidden"]
    flops = 2.0 * params * n_tok
    w, _ = token_bytes(m, quant, n_tok)
    t = max(flops / (card.peak_tflops.bf16.value * 1e12), w / (card.mem_bandwidth_gb_s.value * 1e9)) * 1e3
    return t + sum(kernels_per_layer(kd) for kd in layer_kinds(m)) * GRAPH_US / 1e3


def spec_gain(alpha: float, k: int, draft_ratio: float = 0.0, verify_cost: float = 0.03) -> float:
    e = (1 - alpha ** (k + 1)) / (1 - alpha)
    return e / (k * draft_ratio + 1 + verify_cost * k)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chipcast", type=Path, required=True)
    ap.add_argument("--config", type=Path, help="HF config.json of the chosen model (adds an arm)")
    ap.add_argument("--prompt", type=int, default=120, help="prompt tokens (system ~45 + user 30-80)")
    ap.add_argument("--out", type=int, default=50, help="output tokens")
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    card, rl, W, launch_us = load_chipcast(a.chipcast)
    models = dict(MODELS)
    cfg_dir = Path(__file__).resolve().parent / "configs"
    for f in sorted(cfg_dir.glob("*.config.json")):
        models[f.name.replace(".config.json", "")] = from_hf_config(f)
    if a.config:
        models["chosen"] = from_hf_config(a.config)
    kv_len = a.prompt + a.out // 2
    rows = []
    arms = [("qwen3-1.7b", "Q4_K_M"), ("qwen3-1.7b", "Q8_0"), ("qwen3-1.7b", "BF16"), ("qwen3-1.7b", "FP8"),
            ("qwen3-0.6b", "Q4_K_M"), ("qwen3-4b", "Q4_K_M"), ("qwen3-4b", "Q8_0"), ("qwen3-8b", "Q4_K_M")]
    for extra in [k for k in models if k not in MODELS]:
        arms += [(extra, "Q4_K_M"), (extra, "Q8_0")] + ([(extra, "BF16"), (extra, "FP8")] if extra == "qwen3.5-4b" else [])
    for name, q in arms:
        m = models[name]
        t = per_token(m, q, kv_len, card, rl, W, launch_us)
        lo = per_token(m, q, kv_len, card, rl, W, launch_us, lora_rank=16, merged=False)
        pf = prefill_ms(m, q, a.prompt, card)
        pf_cached = prefill_ms(m, q, a.prompt - 45, card)
        rows.append(dict(arm=f"{name} {q}", weight_mb=round(t["weight_mb"]), kernels=t["kernels"],
                         P0_spec_ms=t["P0_spec"], P1_meas_ms=t["P1_meas"], P2_graph_ms=t["P2_graph"],
                         P2_eager_ms=t["P2_eager"], tok_s_graph=1e3 / t["P2_graph"],
                         lora16_unmerged_ms=lo["P2_graph"], prefill_ms=pf, prefill_cached_ms=pf_cached,
                         gen50_graph_ms=pf + a.out * t["P2_graph"]))
    spec_target = "qwen3.5-4b" if "qwen3.5-4b" in models else "qwen3-1.7b"
    ratio_06_17 = per_token(models["qwen3-0.6b"], "Q4_K_M", kv_len, card, rl, W, launch_us)["P2_graph"] / \
        per_token(models[spec_target], "Q4_K_M", kv_len, card, rl, W, launch_us)["P2_graph"]
    spec = []
    for alpha in (0.4, 0.6, 0.8):
        for k in (1, 3, 5, 8):
            spec.append(dict(alpha=alpha, k=k, ngram=spec_gain(alpha, k),
                             draft06_on_17=spec_gain(alpha, k, ratio_06_17)))
    print(f"chipcast card rtx4090: spec BW {card.mem_bandwidth_gb_s.value} GB/s, measured "
          f"{card.mem_bandwidth_gb_s.measured.value} GB/s; eager launch {launch_us:.2f} us (run rtx4090-20261118a); "
          f"graph launch {GRAPH_US} us ASSUMED. prompt={a.prompt} tok, out={a.out} tok, kv_len={kv_len}.\n")
    print("| arm | weights MB/token | kernels/token | P0 spec ms/tok | P1 meas-BW ms/tok | P2 graphs ms/tok | "
          "P2 eager ms/tok | tok/s (P2 graphs) | +LoRA r16 unmerged ms/tok | prefill ms | prefill, sys prefix cached ms "
          "| 50-tok gen ms (P2 graphs) |")
    print("|" + "---|" * 12)
    for r in rows:
        print(f"| {r['arm']} | {r['weight_mb']} | {r['kernels']} | {r['P0_spec_ms']:.2f} | {r['P1_meas_ms']:.2f} | "
              f"{r['P2_graph_ms']:.2f} | {r['P2_eager_ms']:.2f} | {r['tok_s_graph']:.0f} | "
              f"{r['lora16_unmerged_ms']:.2f} | {r['prefill_ms']:.1f} | {r['prefill_cached_ms']:.1f} | "
              f"{r['gen50_graph_ms']:.0f} |")
    print(f"\nSpeculative decoding, predicted speedup on {spec_target} Q4_K_M (draft = a 0.6B-class Q4_K_M; "
          f"draft/target time ratio {ratio_06_17:.2f}). MTP (1 head, k=1) is the k=1 case with a small draft cost.\n")
    print("| acceptance alpha | draft len k | n-gram lookup | small draft model |")
    print("|---|---|---|---|")
    for s in spec:
        print(f"| {s['alpha']} | {s['k']} | {s['ngram']:.2f}x | {s['draft06_on_17']:.2f}x |")
    if a.json:
        a.json.write_text(json.dumps(dict(rows=rows, spec=spec, launch_us=launch_us, graph_us=GRAPH_US,
                                          prompt=a.prompt, out=a.out), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
