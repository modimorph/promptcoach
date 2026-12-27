#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROMPTS = ROOT / "data" / "clean" / "prompts.jsonl"
SYSTEM = ROOT / "lab" / "prompts" / "rewrite_v0.txt"
AGREE_MIN = 0.90


def is_dev(pid: str, frac: float = 0.1) -> bool:
    return int(hashlib.sha1(pid.encode()).hexdigest()[:8], 16) % 1000 < frac * 1000


def pick(n: int, path: Path = PROMPTS) -> list[dict]:
    rows = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    dev = [r for r in rows if is_dev(r["pid"])]
    dev.sort(key=lambda r: hashlib.sha1(r["pid"].encode()).hexdigest())
    return dev[:n]


def ask(url: str, system: str, text: str, timeout: float = 120) -> str:
    body = {"model": "coach", "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}],
            "temperature": 0, "top_k": 1, "seed": 7, "max_tokens": 160, "stream": False,
            "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(url.rstrip("/") + "/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    j = json.loads(urllib.request.urlopen(req, timeout=timeout).read())
    return j["choices"][0]["message"].get("content") or ""


def prefix_agree(a: str, b: str) -> float:
    if a == b:
        return 1.0
    m = max(len(a), len(b))
    k = 0
    for x, y in zip(a, b):
        if x != y:
            break
        k += 1
    return k / m if m else 1.0


def compare(x: list[str], y: list[str]) -> dict:
    ag = [prefix_agree(a, b) for a, b in zip(x, y)]
    return {"n": len(ag), "exact": sum(a == 1.0 for a in ag), "mean_prefix_agree": round(sum(ag) / len(ag), 4) if ag else None}


def decide(outs: dict, lora_rc: int, merged_rc: int) -> dict:
    r = {"lora_rc": lora_rc, "merged_rc": merged_rc}
    have = {k for k, v in outs.items() if v}
    if "lora" in have and "merged" in have:
        lm = compare(outs["lora"], outs["merged"])
        r["lora_vs_merged"] = lm
        if "base" in have:
            r["lora_vs_base"] = compare(outs["lora"], outs["base"])
            r["merged_vs_base"] = compare(outs["merged"], outs["base"])
        effect = "base" not in have or r["lora_vs_base"]["exact"] < r["lora_vs_base"]["n"]
        if lm["mean_prefix_agree"] is not None and lm["mean_prefix_agree"] >= AGREE_MIN and effect:
            r.update(mode="lora", why=f"LoRA GGUF matches merged (prefix agreement {lm['mean_prefix_agree']}) and changes outputs vs base")
        elif not effect:
            r.update(mode="merged", why="LoRA GGUF output equals base output on every prompt: adapter not applied, or no visible effect (inconclusive)")
        else:
            r.update(mode="merged", why=f"LoRA GGUF differs from merged (prefix agreement {lm['mean_prefix_agree']} < {AGREE_MIN})")
    elif "merged" in have:
        r.update(mode="merged", why="LoRA GGUF missing (convert failed or server refused it)")
    elif "lora" in have:
        r.update(mode="lora", why="merged GGUF missing; LoRA GGUF served UNVERIFIED (no parity)")
    else:
        r.update(mode="sglang", why="no GGUF form of the challenger works: serve the HF adapter through SGLang")
    return r


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["gen", "decide"])
    ap.add_argument("--url", default="http://100.100.0.10:8083")
    ap.add_argument("--label")
    ap.add_argument("--out-dir", "--dir", dest="dir", type=Path, required=True)
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--lora-rc", type=int, default=-1)
    ap.add_argument("--merged-rc", type=int, default=-1)
    a = ap.parse_args(argv)
    a.dir.mkdir(parents=True, exist_ok=True)
    if a.cmd == "gen":
        system = SYSTEM.read_text().strip()
        rows = pick(a.n)
        outs = [ask(a.url, system, r["text"]) for r in rows]
        (a.dir / f"{a.label}.json").write_text(json.dumps({"pids": [r["pid"] for r in rows], "outputs": outs}))
        print(f"GEN {a.label} n={len(outs)} empty={sum(not o for o in outs)}")
        return 0
    outs = {}
    for lab in ("base", "lora", "merged"):
        p = a.dir / f"{lab}.json"
        outs[lab] = json.loads(p.read_text())["outputs"] if p.exists() else None
    r = decide(outs, a.lora_rc, a.merged_rc)
    (a.dir / "parity.json").write_text(json.dumps(r, indent=1))
    print(f"MODE={r['mode']}")
    print(f"WHY={r['why']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
