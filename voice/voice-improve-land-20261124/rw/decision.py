from __future__ import annotations

import json
from pathlib import Path

from . import common as C

NOT_MEASURED = "not measured"
PENDING = "pending: no A/B labels"


def _num(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def judge_value(steps: C.Steps):
    j = steps.get("judge")
    v = _num((j or {}).get("judge_meaning_kept"))
    return v


def build_scores(ev: dict, judge, ab: dict | None) -> tuple[dict, dict]:
    champ = {k: ev["champion"][k] for k in ("guard_fail_rate", "fidelity_violation_rate") if _num(ev["champion"].get(k)) is not None}
    chall = {k: ev["challenger"][k] for k in ("guard_fail_rate", "fidelity_violation_rate", "formal_words")
             if _num(ev["challenger"].get(k)) is not None}
    if judge is not None:
        chall["judge_meaning_kept"] = judge
    if ab:
        chall["ab"] = ab
    return champ, chall


def veto_rows(proto: dict, gate: dict, chall: dict) -> list[dict]:
    out = []
    for v in proto["rewriter"]["veto"]:
        r = gate["numbers"]["vetoes"].get(v["name"], {})
        measured = v.get("key") in chall and not str(r.get("why", "")).startswith("missing")
        limit = r.get("limit", True if v["kind"] == "true" else None)
        if limit is None and _num(r.get("champ")) is not None:
            limit = r["champ"] + r.get("tol", 0) if v["kind"] == "not_above_champion" else r["champ"] - r.get("tol", 0)
        out.append({"name": v["name"], "value": r.get("chall") if measured else NOT_MEASURED, "limit": limit,
                    "pass": bool(r.get("ok")) if measured else None})
    return out


def decide(steps: C.Steps, night: int, state_dir: Path, ab: dict | None = None, aa: dict | None = None, protocol: dict | None = None,
           smoke: bool = False) -> dict:
    from eval import gate as G
    data = steps.get("data") or {}
    train = steps.get("train") or {}
    ev = steps.get("evalgen") or {}
    rec = {"night": night, "date": steps.date, "promote_enabled": False, "smoke": smoke,
           "data": {"coach": int(data.get("coach", 0)), "voice": int(data.get("voice", 0)), "synthetic": int(data.get("synthetic", 0))},
           "train": {k: train.get(k) for k in ("status", "steps_done", "steps_planned", "minutes", "peak_vram_mb", "rank", "qlora", "rows")},
           "primary": PENDING, "failing": [], "vetoes": [], "gate_raw": None}
    if ev.get("status") == "error":
        rec["verdict"] = "error"
        rec["failing"] = [f"evalgen:error ({','.join(ev.get('error_arms') or [])}, rate {ev.get('error_rate')})"]
    elif train.get("status") != "ok" or ev.get("status") != "ok":
        rec["verdict"] = "no_candidate"
        rec["failing"] = [f"train:{train.get('status', 'not run')}"] + ([] if ev.get("status") == "ok" else [f"evalgen:{ev.get('status', 'not run')}"])
    else:
        proto = protocol if protocol is not None else G.load_protocol()
        judge = judge_value(steps)
        champ, chall = build_scores(ev, judge, ab)
        gate = G.decide("rewriter", champ, chall, aa, protocol=proto)
        rows = veto_rows(proto, gate, chall)
        failing = [f"veto:{r['name']}" for r in rows if r["pass"] is False]
        if judge is None:
            failing.append("veto:judge_meaning_kept (not run)")
        prim = gate["numbers"]["primary"]
        if ab and len(ab.get("human") or []) >= 1:
            rec["primary"] = prim
            if not prim.get("ok"):
                failing.append(f"primary:{prim.get('metric')}")
        rec.update(vetoes=rows, failing=failing, gate_raw=gate, verdict="would_not" if failing else "would_promote")
    C.atomic_write(Path(state_dir) / "decisions" / f"{steps.date}-rw.json", rec)
    print(f"decision: night={night} verdict={rec['verdict']} failing={len(rec['failing'])}")
    return rec
