#!/usr/bin/env python3
'confirm.py: second-seed confirm (plan 5.5, change 2; protocol_v2 [confirm]). V3b-2b.'
from __future__ import annotations

import datetime as dt
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PASS_VERDICTS = ("pass", "would_promote")


def v2_confirm(protocol: dict | None = None) -> dict:
    if protocol is None:
        from eval import gate as G
        protocol = G.load_protocol_v2()
    return protocol["confirm"]


def passes(rec: dict | None) -> bool:
    if not isinstance(rec, dict):
        return False
    if rec.get("failing"):
        return False
    gate = rec.get("gate_raw") if isinstance(rec.get("gate_raw"), dict) else {}
    ok = rec.get("verdict") in PASS_VERDICTS or rec.get("decision") == "promote" or gate.get("decision") == "promote"
    bad = rec.get("verdict") in ("would_not", "no_candidate", "reject", "fail") or rec.get("decision") == "reject" \
        or gate.get("decision") == "reject"
    return bool(ok and not bad)


def gains(rec: dict) -> dict[str, float]:
    out = {}
    md = rec.get("metric_deltas")
    if isinstance(md, dict):
        out.update({k: float(v) for k, v in md.items() if isinstance(v, (int, float)) and not isinstance(v, bool)})
    gate = rec.get("gate_raw") if isinstance(rec.get("gate_raw"), dict) else {}
    prim = (gate.get("numbers") or {}).get("primary") or {}
    if "gain" in prim and isinstance(prim["gain"], (int, float)) and prim.get("metric") not in out:
        out[str(prim.get("metric", "primary"))] = float(prim["gain"])
    return out


def needs_confirm(rec: dict, arm: str | None = None, protocol: dict | None = None) -> bool:
    c = v2_confirm(protocol)
    arm = arm or rec.get("arm")
    if arm in c.get("exempt_arms", []):
        return False
    return bool(c.get("required", True))


def schedule(seed1: dict, *, arm: str | None = None, night: str, model: str, minutes_needed: float,
             minutes_free_tonight: float, next_free_night: str | None = None, protocol: dict | None = None) -> dict:
    if not passes(seed1):
        return {"action": "none", "reason": "seed 1 did not pass", "night": night, "model": model}
    if not needs_confirm(seed1, arm, protocol):
        return {"action": "none", "reason": "arm exempt from seed 2", "night": night, "model": model}
    dh = seed1.get("dataset_sha256")
    if not dh:
        return {"action": "blocked", "reason": "seed 1 has no dataset_sha256 (seed 2 needs the same data hash)",
                "night": night, "model": model}
    c = v2_confirm(protocol)
    req = {"night": night, "model": model, "arm": arm or seed1.get("arm"), "dataset_sha256": dh,
           "seed": int(c.get("seeds", 2)), "vary": list(c.get("vary", [])), "minutes_needed": minutes_needed}
    if minutes_free_tonight >= minutes_needed:
        return {**req, "action": "same_night", "run_night": night}
    return {**req, "action": "next_slot", "run_night": next_free_night}


def evaluate(seed1: dict, seed2: dict | None, *, arm: str | None = None, protocol: dict | None = None) -> dict:
    if not passes(seed1):
        return {"verdict": "KEEP", "reason": "seed 1 did not pass", "delta": None, "deltas": {}}
    if not needs_confirm(seed1, arm, protocol):
        g = gains(seed1)
        return {"verdict": "PROMOTE", "reason": "arm exempt from seed 2", "delta": _primary(g), "deltas": g}
    if seed2 is None:
        return {"verdict": "PENDING", "reason": "seed 2 not run yet", "delta": None, "deltas": {}}
    if not seed1.get("dataset_sha256") or seed2.get("dataset_sha256") != seed1.get("dataset_sha256"):
        return {"verdict": "KEEP", "reason": "seed 2 dataset hash differs from seed 1 (or missing)", "delta": None,
                "deltas": {}}
    if seed2.get("seed") is not None and seed2.get("seed") == seed1.get("seed"):
        return {"verdict": "KEEP", "reason": "seed 2 reuses seed 1's seed", "delta": None, "deltas": {}}
    if not passes(seed2):
        return {"verdict": "KEEP", "reason": "seed 2 failed after seed 1 passed", "delta": None, "deltas": {}}
    g1, g2 = gains(seed1), gains(seed2)
    shared = sorted(set(g1) & set(g2))
    if not shared:
        return {"verdict": "KEEP", "reason": "no shared metric between the two seeds", "delta": None, "deltas": {}}
    low = {m: min(g1[m], g2[m]) for m in shared}
    return {"verdict": "PROMOTE", "reason": "both seeds pass", "delta": _primary(low), "deltas": low}


def _primary(g: dict):
    return None if not g else (g.get("primary") if "primary" in g else g[sorted(g)[0]])


def week_key(d: dt.date | None = None) -> str:
    y, w, _ = (d or dt.date.today()).isocalendar()
    return f"{y}-W{w:02d}"


def count_candidate(gate_set: str, state_dir: Path, d: dt.date | None = None, n: int = 1) -> int:
    p = Path(state_dir) / "candidates" / f"{week_key(d)}.json"
    try:
        cur = json.loads(p.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        cur = {}
    cur[gate_set] = int(cur.get(gate_set, 0)) + n
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(cur, sort_keys=True, indent=1) + "\n")
    os.replace(tmp, p)
    return cur[gate_set]


def candidate_counts(state_dir: Path, d: dt.date | None = None) -> dict:
    try:
        return json.loads((Path(state_dir) / "candidates" / f"{week_key(d)}.json").read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def decision_path(state_dir: Path, night: str, model: str, seed2: bool = False) -> Path:
    return Path(state_dir) / "decisions" / f"{night}-{model}{'-seed2' if seed2 else ''}.json"


def load_decision(state_dir: Path, night: str, model: str, seed2: bool = False) -> dict | None:
    try:
        return json.loads(decision_path(state_dir, night, model, seed2).read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def write_request(req: dict, state_dir: Path) -> Path:
    p = Path(state_dir) / "confirm" / f"{req['night']}-{req['model']}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(req, sort_keys=True, indent=1) + "\n")
    return p


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--night", required=True, help="seed 1's night, YYYYMMDD")
    ap.add_argument("--model", required=True)
    ap.add_argument("--state", default=str(ROOT / "state"))
    ap.add_argument("--minutes-needed", type=float, default=0.0)
    ap.add_argument("--minutes-free", type=float, default=0.0)
    ap.add_argument("--next-night")
    ap.add_argument("--evaluate", action="store_true", help="judge seed 1 + seed 2 instead of scheduling")
    a = ap.parse_args(argv)
    s1 = load_decision(Path(a.state), a.night, a.model)
    if s1 is None:
        print("no seed-1 decision file")
        return 2
    if a.evaluate:
        r = evaluate(s1, load_decision(Path(a.state), a.night, a.model, seed2=True))
        print(json.dumps(r, sort_keys=True))
        return 0
    r = schedule(s1, night=a.night, model=a.model, minutes_needed=a.minutes_needed,
                 minutes_free_tonight=a.minutes_free, next_free_night=a.next_night)
    if r["action"] in ("same_night", "next_slot"):
        write_request(r, Path(a.state))
    print(json.dumps(r, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
