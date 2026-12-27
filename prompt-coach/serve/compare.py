#!/usr/bin/env python3
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = HERE / "results"
ARMS = ["base", "plain", "nocache", "nographs", "nofa", "ngram-simple", "ngram-mod", "mtp", "draft", "lora-1",
        "lora-swap-a", "lora-swap-b", "q8", "sglang-bf16", "sglang-fp8", "sglang-ngram"]


def spec_gain(alpha: float, k: int, verify_cost: float = 0.03) -> float:
    if alpha >= 1:
        return (k + 1) / (1 + verify_cost * k)
    return (1 - alpha ** (k + 1)) / (1 - alpha) / (1 + verify_cost * k)


def main() -> int:
    pred = json.loads((RES / "chipcast-predictions.json").read_text())
    by_key = {r["arm"]: r for r in pred["rows"]}
    meas = {}
    for lat in (RES / "latency.jsonl", RES / "results-sglang.jsonl"):
        if lat.exists():
            for line in lat.read_text().splitlines():
                r = json.loads(line)
                meas[r["arm"]] = r
    status = (RES / "pc-status.txt").read_text().strip() if (RES / "pc-status.txt").exists() else "PC down"
    out = ["| arm | model | predicted ms/tok (column) | measured ms/tok | measured / predicted | TTFT ms "
           "| total round trip ms | health RTT ms | prompt tokens / prefill ms | draft acceptance |",
           "|" + "---|" * 10]
    for arm in ARMS:
        r = meas.get(arm)
        if not r:
            out.append(f"| {arm} | - | - | not measured: {status} | - | - | - | - | - | - |")
            continue
        key = (r.get("note") or "qwen3-1.7b Q4_K_M").split(" (")[0]
        if arm == "q8":
            key = key.replace("Q4_K_M", "Q8_0")
        p = by_key.get(key)
        col, pv = "P2_graph", None
        if p:
            if arm == "nographs":
                col, pv = "P2_eager", p["P2_eager_ms"]
            elif arm.startswith("lora"):
                col, pv = "lora16_unmerged", p["lora16_unmerged_ms"]
            elif arm in ("ngram-simple", "ngram-mod", "mtp", "draft", "sglang-ngram") and r.get("accept_rate") is not None:
                k = 1 if arm == "mtp" else 3
                col, pv = f"P2_graph/spec(a={r['accept_rate']:.2f},k={k})", p["P2_graph_ms"] / spec_gain(r["accept_rate"], k)
            else:
                pv = p["P2_graph_ms"]
        m = r.get("ms_per_tok")
        ratio = f"{m / pv:.2f}" if (m and pv) else "-"
        acc = f"{r['accept_rate']:.2f} ({r['draft_accepted']}/{r['draft_n']})" if r.get("accept_rate") is not None else "-"
        out.append(f"| {arm} | {key} | {pv:.2f} ({col}) | {m:.2f} | {ratio} | {r.get('ttft_ms')} | {r.get('total_ms')} "
                   f"| {r.get('health_rtt_ms')} | {r.get('prompt_n')} / {r.get('prompt_ms')} | {acc} |"
                   if pv and m else
                   f"| {arm} | {key} | - | {m} | - | {r.get('ttft_ms')} | {r.get('total_ms')} | {r.get('health_rtt_ms')} "
                   f"| {r.get('prompt_n')} / {r.get('prompt_ms')} | {acc} |")
    bench = RES / "llama-bench.jsonl"
    if bench.exists():
        out += ["", "llama-bench (-r 1, one warm-up + one run): model | fa | n_prompt | n_gen | avg tok/s", ""]
        for line in bench.read_text().splitlines():
            b = json.loads(line)
            out.append(f"- {Path(b.get('model_filename', '?')).name} | fa={b.get('flash_attn')} | p={b.get('n_prompt')} "
                       f"| n={b.get('n_gen')} | {b.get('avg_ts')}")
    (RES / "latency-table.md").write_text("\n".join(out) + "\n")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
