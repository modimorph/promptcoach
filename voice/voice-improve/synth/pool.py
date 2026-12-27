from __future__ import annotations

import json
import os
import random
from pathlib import Path

from . import common as C

REQUIRED = ("id", "source_id", "engine", "date", "verdict", "sha256", "synthetic")
SETS_DIR = C.ROOT / "eval" / "sets"
ID_KEYS = ("id", "utt_id", "utt", "source_id", "clip_id")


class PoolError(ValueError):
    pass


def eval_ids(sets_dir=SETS_DIR, locked_ids_file: str | None = None) -> set[str]:
    ids: set[str] = set()

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k in ID_KEYS and isinstance(v, str):
                    ids.add(v)
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    for p in sorted(Path(sets_dir).glob("*.json")):
        try:
            walk(json.loads(p.read_text(encoding="utf-8")))
        except (ValueError, OSError):
            continue
    lf = locked_ids_file or os.environ.get("VI_LOCKED_IDS")
    if lf and Path(lf).exists():
        ids |= {x.strip() for x in Path(lf).read_text().split() if x.strip()}
    return ids


class Pool:
    def __init__(self, root, sets_dir=SETS_DIR, locked_ids_file: str | None = None):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.index = self.root / "index.jsonl"
        self.sets_dir, self.locked_ids_file = sets_dir, locked_ids_file

    def entries(self, kind: str | None = None, verdict: str | None = None) -> list[dict]:
        out = []
        if self.index.exists():
            for ln in self.index.read_text(encoding="utf-8").splitlines():
                try:
                    r = json.loads(ln)
                except ValueError:
                    continue
                if (kind is None or r.get("kind") == kind) and (verdict is None or r.get("verdict") == verdict):
                    out.append(r)
        return out

    def ids(self) -> set[str]:
        return {r["id"] for r in self.entries()}

    def add(self, rec: dict) -> bool:
        miss = [k for k in REQUIRED if k not in rec]
        if miss:
            raise PoolError(f"missing fields: {miss}")
        if rec["synthetic"] is not True:
            raise PoolError("synthetic must be true")
        ev = eval_ids(self.sets_dir, self.locked_ids_file)
        if rec["id"] in ev or rec["source_id"] in ev:
            raise PoolError("id or source id is in an eval set")
        if rec["id"] in self.ids():
            return False
        with open(self.index, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, sort_keys=True, ensure_ascii=False) + "\n")
        return True

    def add_many(self, recs: list[dict]) -> dict:
        added = skipped = 0
        for r in recs:
            if self.add(r):
                added += 1
            else:
                skipped += 1
        return {"added": added, "already_there": skipped}

    def mix(self, real: list, share: float, seed: int = 3, kind: str | None = None, weight=None) -> list:
        if not (0.0 <= share < 1.0):
            raise PoolError("share must be in [0, 1)")
        out = list(real)
        if share == 0 or not real:
            return out
        w = weight or (lambda _x: 1.0)
        real_w = sum(w(x) for x in real)
        want = real_w * share / (1.0 - share)
        cand = self.entries(kind=kind, verdict="keep")
        random.Random(seed).shuffle(cand)
        got = 0.0
        for c in cand:
            if got >= want:
                break
            out.append(c)
            got += w(c)
        return out
