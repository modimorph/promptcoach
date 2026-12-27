from __future__ import annotations

import argparse
import datetime as dt
import json
import sys

from . import config as C
from . import prompts as PR
from .harvest import read_jsonl

DEFAULTS = {"min_events": 30, "min_approve": 10, "keep_quantile": 0.10, "lo": 0.50, "hi": 0.90}


def quantile(xs: list[float], q: float) -> float:
    s = sorted(xs)
    i = q * (len(s) - 1)
    a, b = int(i), min(int(i) + 1, len(s) - 1)
    return s[a] + (s[b] - s[a]) * (i - a)


def compute_floor(approve_cos: list[float], deny_cos: list[float], p: dict | None = None) -> dict:
    p = {**DEFAULTS, **(p or {})}
    f = min(max(quantile(approve_cos, p["keep_quantile"]), p["lo"]), p["hi"])
    return {"emb_min": round(f, 3), "n_approve": len(approve_cos), "n_deny": len(deny_cos),
            "deny_below_floor": sum(c < f for c in deny_cos), "approve_below_floor": sum(c < f for c in approve_cos)}


def labelled_pairs(events: list[dict]) -> tuple[list[str], list[tuple[str, str]], list[tuple[str, str]]]:
    ap, de = [], []
    n = 0
    for e in events:
        if PR.event_prompt_version(e) != PR.base_version() or e.get("spans") or e.get("segments"):
            continue
        if e.get("decision") in ("approve", "deny") and e.get("original") and e.get("rewrite") and e["original"] != e["rewrite"]:
            n += 1
            (ap if e["decision"] == "approve" else de).append((e["original"], e["rewrite"]))
    return [], ap, de


def run(cfg: dict, embed=None, now: dt.datetime | None = None) -> dict:
    p = {**DEFAULTS, **cfg.get("recal", {})}
    d = C.P(cfg["paths"]["data_dir"])
    events = read_jsonl(d / "clean" / "events.jsonl") if (d / "clean" / "events.jsonl").exists() else []
    _, ap, de = labelled_pairs(events)
    out_path = C.P(cfg["paths"]["state_dir"]) / "emb_floor.json"
    now = now or dt.datetime.now().astimezone()
    n = len(ap) + len(de)
    if n < p["min_events"] or len(ap) < p["min_approve"]:
        res = {"ready": False, "n_labelled": n, "n_approve": len(ap), "need": p["min_events"], "ts": now.isoformat(timespec="seconds")}
        return res
    if embed is None:
        embed = default_embed(cfg)
    cs = embed(ap + de)
    res = compute_floor(cs[:len(ap)], cs[len(ap):], p)
    res.update({"ready": True, "n_labelled": n, "prompt_version": PR.base_version(), "ts": now.isoformat(timespec="seconds"),
                "method": f"p{int(p['keep_quantile']*100)} of approved cosine, clamp [{p['lo']},{p['hi']}]",
                "previous_emb_min": cfg["gate"]["emb_min"]})
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(res, indent=1))
    return res


def default_embed(cfg: dict):
    import os
    os.environ.setdefault("CUDA_VISIBLE_DEVICES", "")
    from sentence_transformers import SentenceTransformer
    from sentence_transformers.util import cos_sim
    m = SentenceTransformer(cfg["scorers"]["emb_model"], device="cpu")

    def embed(pairs):
        out = []
        for a, b in pairs:
            e = m.encode([a, b], convert_to_tensor=True, normalize_embeddings=True)
            out.append(float(cos_sim(e[0], e[1])))
        return out
    return embed


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    a = ap.parse_args(argv)
    print(json.dumps(run(C.load(a.config))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
