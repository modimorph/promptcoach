#!/usr/bin/env python3
import json, sys, os
sys.path.insert(0, "/mnt/c/cluster/prompt-coach/lab")
from coachlab.scorers import RealScorers
from coachlab.gate import meaning_ok
sc = RealScorers("sentence-transformers/all-MiniLM-L6-v2", "cross-encoder/nli-deberta-v3-base", "", device="cpu")
cfg = {"emb_min": 0.80, "nli_min": 0.50}
rows = json.load(open(sys.argv[1]))
for r in rows:
    ok, d = meaning_ok(r["input"], r["out"], sc, cfg)
    r["guard_ok"] = bool(ok); r["guard"] = {k: round(v, 3) for k, v in d.items()}
json.dump(rows, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)
print(sum(r["guard_ok"] for r in rows), "/", len(rows), "pass")
