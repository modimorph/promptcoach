#!/usr/bin/env python3
'results.py: the append-only results log (plan 5.5; GOVERNANCE.md section 4). V3b-2c.'
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    import tomllib as _toml
except ModuleNotFoundError:  # pragma: no cover
    import tomli as _toml

FIELDS = ("date", "model", "arm", "data_mix", "metrics", "verdict", "issues", "next_idea")
OPTIONAL = ("lineage", "budget")
MODELS = ("rewriter", "asr", "tts")
MODEL_ALIAS = {"rw": "rewriter", "rewriter": "rewriter", "asr": "asr", "tts": "tts"}
VERDICT_PREFIXES = ("SKIPPED: ", "ABORTED: ")
VERDICTS = ("PROMOTE", "KEEP")
MAX_STR = 400
DEFAULT_RESULTS = ROOT / "results" / "results.jsonl"
DEFAULT_STATE = ROOT / "state"
ARMS_TOML = Path(__file__).resolve().parent / "arms.toml"


class BadEntry(ValueError):
    pass


def _walk_strings(x, path="entry"):
    if isinstance(x, str):
        yield path, x
    elif isinstance(x, dict):
        for k, v in x.items():
            yield from _walk_strings(k, f"{path}.key")
            yield from _walk_strings(v, f"{path}.{k}")
    elif isinstance(x, (list, tuple)):
        for i, v in enumerate(x):
            yield from _walk_strings(v, f"{path}[{i}]")


def valid_verdict(v) -> bool:
    return isinstance(v, str) and (v in VERDICTS or any(v.startswith(p) and len(v) > len(p) for p in VERDICT_PREFIXES))


def validate(entry: dict) -> dict:
    if not isinstance(entry, dict):
        raise BadEntry("entry is not an object")
    missing = [f for f in FIELDS if f not in entry]
    if missing:
        raise BadEntry(f"missing fields: {', '.join(missing)}")
    extra = [k for k in entry if k not in FIELDS and k not in OPTIONAL]
    if extra:
        raise BadEntry(f"unknown fields: {', '.join(sorted(extra))}")
    try:
        dt.date.fromisoformat(str(entry["date"]))
    except ValueError:
        raise BadEntry("date must be YYYY-MM-DD") from None
    if entry["model"] not in MODELS:
        raise BadEntry(f"model must be one of {MODELS}")
    if not entry["arm"] or not isinstance(entry["arm"], str):
        raise BadEntry("arm must be a non-empty string (arm id and seed, e.g. R1-s1)")
    if not valid_verdict(entry["verdict"]):
        raise BadEntry("verdict must be PROMOTE, KEEP, SKIPPED: <reason> or ABORTED: <reason>")
    for p, s in _walk_strings(entry):
        if len(s) > MAX_STR:
            raise BadEntry(f"{p}: string of {len(s)} chars refused (counts, ids and numbers only)")
    return entry


def _key(e: dict) -> tuple:
    return (e.get("date"), e.get("model"), e.get("arm"), e.get("verdict"))


def read_all(path: Path | str | None = None) -> list[dict]:
    p = Path(path) if path else DEFAULT_RESULTS
    if not p.exists():
        return []
    out = []
    for line in p.read_text().splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                out.append({"_corrupt": True})
    return out


def append_entry(entry: dict, path: Path | str | None = None) -> bool:
    validate(entry)
    p = Path(path) if path else DEFAULT_RESULTS
    p.parent.mkdir(parents=True, exist_ok=True)
    if any(_key(e) == _key(entry) for e in read_all(p)):
        return False
    line = json.dumps(entry, sort_keys=True, ensure_ascii=False, default=str)
    with open(p, "a", encoding="utf-8") as f:
        f.write(line + "\n")
        f.flush()
        os.fsync(f.fileno())
    return True


def load_arms(path: Path | str | None = None) -> dict:
    with open(Path(path) if path else ARMS_TOML, "rb") as f:
        return _toml.load(f)


def arm_of(arm_id: str, arms: dict | None = None) -> dict:
    arms = arms or load_arms()
    base = str(arm_id).split("-")[0]
    return (arms.get("arm") or {}).get(base, {})


def lineage_line(*, night: str, model: str, arm: str, seed: int | None, dataset_sha256: str | None,
                 parent: str | None = None, arms_sha256: str | None = None, protocol_v2_sha256: str | None = None) -> str:
    h = lambda x: (str(x)[:12] if x else "-")  # noqa: E731
    return (f"night={night} model={model} arm={arm} seed={seed if seed is not None else '-'} data={h(dataset_sha256)} "
            f"parent={parent or '-'} arms={h(arms_sha256)} proto_v2={h(protocol_v2_sha256)}")


def budget_stamp(arm_id: str, *, minutes_used: float, budget_min: float | None = None, arms: dict | None = None,
                 stopped_at_checkpoint: bool = False) -> dict:
    b = budget_min if budget_min is not None else arm_of(arm_id, arms).get("budget_min")
    used = round(float(minutes_used), 1)
    if b is None:
        return {"budget_min": None, "used_min": used, "over_budget": None, "issue": "no budget in arms.toml"}
    over = used > float(b)
    issue = ""
    if over:
        issue = f"over budget ({used} of {b} min" + ("; stopped at checkpoint" if stopped_at_checkpoint else "") + ")"
    return {"budget_min": b, "used_min": used, "over_budget": over, "issue": issue}


class BudgetClock:

    def __init__(self, arm_id: str, budget_min: float | None = None, arms: dict | None = None, now=None):
        self.arm_id = arm_id
        self.budget = budget_min if budget_min is not None else arm_of(arm_id, arms).get("budget_min")
        self._now = now or (lambda: dt.datetime.now().timestamp())
        self.t0 = self._now()
        self.stopped = False

    def minutes(self) -> float:
        return (self._now() - self.t0) / 60.0

    def over(self) -> bool:
        return self.budget is not None and self.minutes() > float(self.budget)

    def checkpoint(self) -> bool:
        if self.over():
            self.stopped = True
        return self.stopped

    def stamp(self) -> dict:
        return budget_stamp(self.arm_id, minutes_used=self.minutes(), budget_min=self.budget,
                            stopped_at_checkpoint=self.stopped)


def _num(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def _primary(rec: dict) -> dict:
    p = rec.get("primary")
    if not isinstance(p, dict):
        p = ((rec.get("gate_raw") or {}).get("numbers") or {}).get("primary") or {}
    return p if isinstance(p, dict) else {}


def _ci(p: dict):
    for lo, hi in (("lb95", "ub95"), ("lo", "hi")):
        if _num(p.get(lo)) is not None and _num(p.get(hi)) is not None:
            return [p[lo], p[hi]]
    return None


def veto_summary(rec: dict) -> dict:
    out = {}
    for v in rec.get("vetoes") or []:
        if isinstance(v, dict) and v.get("name"):
            out[v["name"]] = "pass" if v.get("pass") is True else "fail" if v.get("pass") is False else "not measured"
    if not out:
        raw = (((rec.get("gate_raw") or {}).get("numbers") or {}).get("vetoes")) or {}
        for k, r in raw.items():
            if isinstance(r, dict):
                out[k] = "pass" if r.get("ok") else "fail"
    return out


def metrics_block(seed1: dict, seed2: dict | None, candidates: int | None) -> dict:
    p = _primary(seed1)
    m = {"primary": p.get("metric") if isinstance(p, dict) else None,
         "delta": _num(p.get("gain")), "ci95": _ci(p), "mde": _num(p.get("mde")),
         "vetoes": veto_summary(seed1), "seed2_delta": None, "candidates": candidates}
    if not m["primary"] and isinstance(seed1.get("primary"), str):
        m["primary"] = seed1["primary"]
    md = seed1.get("metric_deltas")
    if m["delta"] is None and isinstance(md, dict):
        m["delta"] = _num(md.get("primary")) if "primary" in md else None
    if seed2:
        p2 = _primary(seed2)
        m["seed2_delta"] = _num(p2.get("gain"))
        if m["seed2_delta"] is None and isinstance(seed2.get("metric_deltas"), dict):
            vals = [v for v in seed2["metric_deltas"].values() if _num(v) is not None]
            m["seed2_delta"] = vals[0] if vals else None
    return m


def data_mix(rec: dict, arm_id: str, arms: dict | None = None) -> dict:
    recipe = arm_of(arm_id, arms).get("recipe", {}) or {}
    d = rec.get("data") if isinstance(rec.get("data"), dict) else {}
    mix = {"rows": {k: int(v) for k, v in d.items() if _num(v) is not None},
           "synthetic_pct": recipe.get("synthetic_pct"), "replay_pct": recipe.get("replay_pct"),
           "dataset_sha256": (str(rec["dataset_sha256"])[:12] if rec.get("dataset_sha256") else None)}
    if isinstance(rec.get("data_mix"), dict):
        mix.update({k: v for k, v in rec["data_mix"].items() if k not in mix or mix[k] is None})
    return mix


def verdict_from(rec: dict, promoted: bool | None, seed2: dict | None = None, arm_id: str | None = None) -> tuple[str, str]:
    import confirm as CF
    v = rec.get("verdict")
    if v == "no_candidate":
        why = ", ".join(str(x) for x in (rec.get("failing") or [])) or "no candidate"
        reason = "time" if "deadline" in why else "vram" if "vram" in why else "data"
        return f"SKIPPED: {reason}", why
    if not CF.passes(rec):
        return "KEEP", "seed 1 did not pass"
    if promoted is True:
        return "PROMOTE", ""
    if CF.needs_confirm(rec, arm_id) and seed2 is not None and not CF.passes(seed2):
        return "KEEP", "seed 2 failed after seed 1 passed"
    if CF.needs_confirm(rec, arm_id) and seed2 is None:
        return "KEEP", "seed 2 pending; champion stays"
    return "KEEP", "promotion not run tonight" if promoted is None else "promote.py refused"


def entry_from_decision(rec: dict, *, night: str, model: str, arm_id: str | None = None, seed: int | None = 1,
                        promoted: bool | None = None, seed2: dict | None = None, state_dir: Path | None = None,
                        issues: list[str] | None = None, next_idea: str = "", parent: str | None = None,
                        minutes_used: float | None = None, arms: dict | None = None,
                        hashes: dict | None = None) -> dict:
    import confirm as CF
    model = MODEL_ALIAS.get(model, model)
    arm_base = arm_id or rec.get("arm") or {"rewriter": "R1", "asr": "A1", "tts": "T1"}[model]
    arm = f"{arm_base}-s{seed}" if seed is not None and "-" not in arm_base else arm_base
    arms = arms or load_arms()
    gate_set = arm_of(arm, arms).get("gate_set")
    d = dt.datetime.strptime(night[:8], "%Y%m%d").date()
    cand = None
    if state_dir is not None and gate_set:
        cand = CF.candidate_counts(Path(state_dir), d).get(gate_set)
    verdict, why = verdict_from(rec, promoted, seed2, arm_base)
    iss = list(issues or [])
    if why:
        iss.append(why)
    budget = None
    if minutes_used is not None:
        budget = budget_stamp(arm_base, minutes_used=minutes_used, arms=arms)
        if budget["issue"]:
            iss.append(budget["issue"])
    h = hashes or {}
    entry = {"date": d.isoformat(), "model": model, "arm": arm, "data_mix": data_mix(rec, arm_base, arms),
             "metrics": metrics_block(rec, seed2, cand), "verdict": verdict, "issues": "; ".join(i for i in iss if i),
             "next_idea": next_idea}
    entry["lineage"] = lineage_line(night=night[:8], model=model, arm=arm, seed=seed, dataset_sha256=rec.get("dataset_sha256"),
                                    parent=parent, arms_sha256=h.get("arms"), protocol_v2_sha256=h.get("protocol_v2"))
    if budget is not None:
        entry["budget"] = budget
    return entry


def skipped_entry(*, night: str, model: str, arm: str, reason: str, issues: str = "", next_idea: str = "") -> dict:
    d = dt.datetime.strptime(night[:8], "%Y%m%d").date()
    return {"date": d.isoformat(), "model": MODEL_ALIAS.get(model, model), "arm": arm,
            "data_mix": {"rows": {}, "synthetic_pct": None, "replay_pct": None, "dataset_sha256": None},
            "metrics": {"primary": None, "delta": None, "ci95": None, "mde": None, "vetoes": {}, "seed2_delta": None,
                        "candidates": None},
            "verdict": f"SKIPPED: {reason}", "issues": issues, "next_idea": next_idea,
            "lineage": lineage_line(night=night[:8], model=model, arm=arm, seed=None, dataset_sha256=None)}


def night_decisions(state_dir: Path | str, night: str) -> list[tuple[str, bool, Path]]:
    out = []
    for p in sorted((Path(state_dir) / "decisions").glob(f"{night}-*.json")):
        stem = p.stem[len(night) + 1:]
        seed2 = stem.endswith("-seed2")
        model = MODEL_ALIAS.get(stem[:-6] if seed2 else stem)
        if model:
            out.append((model, seed2, p))
    return out


def entries_for_night(state_dir: Path | str, night: str, *, issues: list[str] | None = None, promoted: dict | None = None,
                      arms: dict | None = None, hashes: dict | None = None) -> list[dict]:
    files = night_decisions(state_dir, night)
    seed2 = {m: json.loads(p.read_text()) for m, s2, p in files if s2}
    out = []
    for m, s2, p in files:
        if s2:
            continue
        rec = json.loads(p.read_text())
        out.append(entry_from_decision(rec, night=night, model=m, promoted=(promoted or {}).get(m), seed2=seed2.get(m),
                                       state_dir=Path(state_dir), issues=issues, arms=arms, hashes=hashes))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--night", required=True)
    ap.add_argument("--state", default=str(DEFAULT_STATE))
    ap.add_argument("--results", default=str(DEFAULT_RESULTS))
    ap.add_argument("--issue", action="append", default=[], help="a line for the issues cell (e.g. verify_eval text)")
    ap.add_argument("--dry", action="store_true", help="print counts only, write nothing")
    a = ap.parse_args(argv)
    es = entries_for_night(a.state, a.night, issues=a.issue)
    n = 0
    for e in es:
        if a.dry:
            print(f"would append: {e['date']} {e['model']} {e['arm']} {e['verdict']}")
        elif append_entry(e, a.results):
            n += 1
    print(f"results: {len(es)} decision(s), {n} appended")
    return 0


if __name__ == "__main__":
    sys.exit(main())
