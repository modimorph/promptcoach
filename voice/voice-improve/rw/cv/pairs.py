from __future__ import annotations

import json
from pathlib import Path

from rw import common as C

MIN_REAL = 200
HELDOUT = 20
FORMAL_PROMPT = ("Rewrite the clause in a formal, elevated register: swap plain words for formal ones "
                 "(use utilise, commence, assist, obtain, approximately). Keep the meaning. Output only the rewrite.")


def _clean(s) -> str:
    return " ".join(s.split()) if isinstance(s, str) else ""


def real_pairs(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        i, a, n = _clean(r.get("input")), _clean(r.get("accepted")), _clean(r.get("rejected"))
        if i and a and n and a != n:
            out.append({"id": r.get("id") or C.text_hash(i), "input": i, "pos": a, "neg": n, "kind": "real"})
    return out


def base_formal_pairs(rows: list[dict], formal_fn) -> list[dict]:
    out = []
    for r in rows:
        i, a = _clean(r.get("input")), _clean(r.get("accepted"))
        if not (i and a):
            continue
        n = _clean(formal_fn(i))
        if n and n != a:
            out.append({"id": r.get("id") or C.text_hash(i), "input": i, "pos": a, "neg": n, "kind": "base_formal"})
    return out


def exclude_gate(pairs: list[dict], gate: dict) -> list[dict]:
    return [p for p in pairs if p["id"] not in gate["ids"] and C.text_hash(p["input"]) not in gate["hashes"]]


def split(pairs: list[dict], heldout: int = HELDOUT) -> tuple[list[dict], list[dict]]:
    order = sorted(pairs, key=lambda p: C.text_hash(p["id"]))
    return order[heldout:], order[:heldout]


def build(real_rows: list[dict], accepted_rows: list[dict], formal_fn, gate: dict, min_real: int = MIN_REAL,
          heldout: int = HELDOUT) -> dict:
    ps = exclude_gate(real_pairs(real_rows), gate)
    topped = False
    if len(ps) < min_real:
        seen = {p["id"] for p in ps}
        extra = [r for r in accepted_rows if (r.get("id") or C.text_hash(_clean(r.get("input")))) not in seen]
        ps += exclude_gate(base_formal_pairs(extra, formal_fn), gate)
        topped = True
    train, held = split(ps, heldout)
    return {"train": train, "heldout": held, "counts": {
        "real": sum(p["kind"] == "real" for p in ps), "base_formal": sum(p["kind"] == "base_formal" for p in ps),
        "train": len(train), "heldout": len(held), "topped_up": topped}}


def write(res: dict, out: Path) -> dict:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for k in ("train", "heldout"):
        (out / f"pairs_{k}.jsonl").write_text("".join(json.dumps(p, ensure_ascii=False) + "\n" for p in res[k]), encoding="utf-8")
    return res["counts"]
