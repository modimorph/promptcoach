from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from rw import common as C


def pick_pairs(items: list[dict], champ: dict, chall: dict, n: int = 30) -> list[dict]:
    diff = [it for it in items if champ.get(it["id"]) and chall.get(it["id"]) and champ[it["id"]].strip() != chall[it["id"]].strip()]
    diff.sort(key=lambda it: C.text_hash(it["id"]))
    return [{"key": it["id"], "input": it["src"], "x": champ[it["id"]], "y": chall[it["id"]], "stratum": "period",
             "src_x": "lora", "src_y": "vector"} for it in diff[:n]]


def build(items, champ, chall, out: Path, sheet_id: str, n: int = 30) -> dict:
    C.add_paths()
    from coachlab import labels as L
    pairs = pick_pairs(items, champ, chall, n)
    if not pairs:
        return {"path": None, "n": 0}
    path = L.build_sheet(pairs, Path(out), sheet_id)
    return {"path": str(path), "n": len(pairs)}


def lower_bound(sheet: Path, seed: int = 7) -> dict:
    C.add_paths()
    from coachlab import labels as L
    from eval import stats as S
    rows = [json.loads(l) for l in (Path(sheet) / "labels.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    votes = [L.VOTE[r["human"]] for r in rows]
    if not votes:
        return {"n": 0, "lb95": None}
    r = S.ppi_winrate(votes, seed=seed)
    return {"n": len(votes), "point": r.get("point"), "lb95": r.get("lb95")}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gate", default=str(C.ROOT / "eval/sets/rw_gate.json"))
    ap.add_argument("--champ", required=True, help="outputs_lora.jsonl")
    ap.add_argument("--chall", required=True, help="outputs_vX.jsonl")
    ap.add_argument("--out", required=True)
    ap.add_argument("--id", required=True)
    a = ap.parse_args(argv)
    rd = lambda p: {r["id"]: r["out"] for r in map(json.loads, Path(p).read_text(encoding="utf-8").splitlines()) if r.get("out")}
    items = json.loads(Path(a.gate).read_text(encoding="utf-8"))["items"]
    print(json.dumps(build(items, rd(a.champ), rd(a.chall), Path(a.out), a.id)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
