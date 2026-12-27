from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Callable, Protocol

from . import evidence as EV
from . import grammar as GR
from . import textops as T


class Scorers(Protocol):
    def meaning(self, a: str, b: str) -> dict: ...
    def judge(self, inp: str, out_a: str, out_b: str) -> str: ...


@dataclass
class GateResult:
    decision: str
    gates: dict = field(default_factory=dict)
    metrics: dict = field(default_factory=dict)

    @property
    def failing(self) -> list[str]:
        return [k for k, v in self.gates.items() if not v["pass"]]


def auc(scores: list[float], labels: list[int]) -> float | None:
    n_pos = sum(1 for l in labels if l)
    n_neg = len(labels) - n_pos
    if not n_pos or not n_neg:
        return None
    order = sorted(range(len(scores)), key=lambda i: scores[i])
    ranks = [0.0] * len(scores)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and scores[order[j + 1]] == scores[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    r_pos = sum(r for r, l in zip(ranks, labels) if l)
    return (r_pos - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg)


def bootstrap_lb(values: list[float], n: int, seed: int, alpha: float = 0.05) -> float:
    if not values:
        return float("nan")
    rng = random.Random(seed)
    k = len(values)
    means = sorted(sum(values[rng.randrange(k)] for _ in range(k)) / k for _ in range(n))
    return means[int(alpha / 2 * n)]


def paired_auc_diff_lb(a: list[float], b: list[float], y: list[int], n: int, seed: int) -> tuple[float, float]:
    point = auc(b, y) - auc(a, y)
    rng = random.Random(seed)
    k, diffs = len(y), []
    for _ in range(n):
        idx = [rng.randrange(k) for _ in range(k)]
        yy = [y[i] for i in idx]
        x1, x2 = auc([a[i] for i in idx], yy), auc([b[i] for i in idx], yy)
        if x1 is not None and x2 is not None:
            diffs.append(x2 - x1)
    diffs.sort()
    return point, (diffs[int(0.025 * len(diffs))] if diffs else float("nan"))


def meaning_guard_pass(fail_chall: int, fail_champ: int, n: int, ceiling: float) -> bool:
    n = max(1, n)
    return fail_chall / n <= ceiling + 1e-12 and (fail_chall < fail_champ or fail_chall == fail_champ == 0)


def meaning_ok(inp: str, out: str, sc: Scorers, cfg: dict) -> tuple[bool, dict]:
    er = T.edit_ratio(inp, out)
    if er == 0.0:
        return True, {"edit": 0.0}
    m = sc.meaning(inp, out)
    ok = m["emb"] >= cfg["emb_min"] and m["nli_fwd"] >= cfg["nli_min"] and m["nli_bwd"] >= cfg["nli_min"] and er <= 0.5
    return ok, {**m, "edit": er}


def swapped_judge(inp: str, champ: str, chall: str, sc: Scorers) -> float:
    if champ.strip() == chall.strip():
        return 0.5
    j = sc.judge if hasattr(sc, "judge") else sc
    j1 = j(inp, champ, chall)
    j2 = j(inp, chall, champ)
    if j1 == "B" and j2 == "A":
        return 1.0
    if j1 == "A" and j2 == "B":
        return 0.0
    return 0.5


def item_key(it: dict, i: int) -> str:
    return str(it.get("gid", i))


def _judge_panel(sc: Scorers, cfg: dict, judges: dict | None) -> dict:
    return judges or {"writer": {"family": getattr(sc, "judge_family", cfg.get("teacher_family", "qwen")), "fn": sc.judge}}


def _grammar_gate(golden: list[dict], sc, cfg: dict, n_boot: int, seed: int) -> dict:
    fn = getattr(sc, "grammar", None)
    mode = cfg.get("grammar_mode", "block")
    if not callable(fn) or not golden:
        return {"pass": True, "status": "unavailable", "note": "no grammar backend (config [grammar])"}
    d = []
    for it in golden:
        a, b = fn(it["champ_out"]), fn(it["chall_out"])
        if a is None or b is None:
            return {"pass": True, "status": "unavailable", "note": "grammar backend did not answer"}
        d.append(GR.per_100w(b, it["chall_out"]) - GR.per_100w(a, it["champ_out"]))
    worse_lb = bootstrap_lb(d, n_boot, seed)
    imp = [-x for x in d]
    out = {"value": round(EV.mean(d), 3), "lb95": round(worse_lb, 3), "improve": round(EV.mean(imp), 3),
           "improve_lb": round(bootstrap_lb(imp, n_boot, seed), 3), "n": len(d), "mode": mode}
    out["pass"] = mode != "block" or worse_lb <= float(cfg.get("grammar_tol", 0.0))
    return out


def evaluate(golden: list[dict], heldout: list[dict], sc: Scorers, cfg: dict,
             judge_items: list[dict] | None = None, arm: str | None = None, judges: dict | None = None,
             calib: dict | None = None, human: dict | None = None) -> GateResult:
    R = GateResult("reject")
    g = R.gates
    n_boot, seed = int(cfg.get("bootstrap", 2000)), int(cfg.get("seed", 7))
    teacher_family = cfg.get("teacher_family", "qwen")

    g["golden_size"] = {"pass": len(golden) >= cfg["min_golden"], "value": len(golden)}

    fails = {"champ": 0, "chall": 0}
    for it in golden:
        for who in fails:
            ok, _ = meaning_ok(it["input"], it[f"{who}_out"], sc, cfg)
            fails[who] += not ok
    n = max(1, len(golden))
    fr_chall, fr_champ = fails["chall"] / n, fails["champ"] / n
    g["meaning_guard"] = {"pass": meaning_guard_pass(fails["chall"], fails["champ"], n, cfg["max_guard_fail_rate"]),
                          "value": round(fr_chall, 4), "champion": round(fr_champ, 4), "ceiling": cfg["max_guard_fail_rate"]}

    keep = [it for it in golden if it["kind"] == "keep"]
    if keep:
        kr = {w: sum(T.edit_ratio(it["input"], it[f"{w}_out"]) <= cfg["keep_max_edit"] for it in keep) / len(keep) for w in ("champ", "chall")}
        g["keep_items"] = {"pass": kr["chall"] >= kr["champ"], "value": round(kr["chall"], 4), "champion": round(kr["champ"], 4), "n": len(keep)}
    else:
        g["keep_items"] = {"pass": True, "value": None, "note": "no keep items"}

    lc = sum(len(it["chall_out"]) for it in golden) / n
    lh = sum(len(it["champ_out"]) for it in golden) / n
    li = sum(len(it["input"]) for it in golden) / n
    lr, gr = lc / max(1.0, lh), lc / max(1.0, li)
    g["length"] = {"pass": lr <= cfg["max_len_ratio"] or gr <= cfg.get("max_growth_vs_input", 1.35), "value": round(lr, 4), "vs_input": round(gr, 4)}

    g["grammar"] = _grammar_gate(golden, sc, cfg, n_boot, seed)

    items = judge_items if judge_items is not None else [it for it in golden if it["kind"] == "rewrite"]
    calib = calib or {}
    jres, votes = {}, {}
    for name, j in _judge_panel(sc, cfg, judges).items():
        w = [swapped_judge(it["input"], it["champ_out"], it["chall_out"], j["fn"]) for it in items]
        votes[name] = w
        ok, why = EV.trusted(name, j["family"], calib.get(name), cfg)
        c = calib.get(name) or {}
        self_fam = j["family"] == teacher_family
        jres[name] = {"family": j["family"], "self_family": self_fam, "value": round(EV.mean(w), 4) if w else None,
                      "lb95": round(bootstrap_lb(w, n_boot, seed), 4) if w else float("nan"),
                      "ub95": round(EV.boot_ci(w, n_boot, seed)[1], 4) if w else float("nan"), "n": len(w),
                      "wins": w.count(1.0), "losses": w.count(0.0), "ties": w.count(0.5), "trusted": ok, "why": why,
                      "agree": c.get("agree_period") if self_fam else c.get("agree")}

    y = [int(h["label"]) for h in heldout]
    if len(y) >= cfg["min_heldout_labels"] and 0 < sum(y) < len(y):
        d, dlb = paired_auc_diff_lb([h["champ_score"] for h in heldout], [h["chall_score"] for h in heldout], y, n_boot, seed)
        g["approval"] = {"pass": dlb >= -cfg["approval_tol"], "value": round(d, 4), "lb95": round(dlb, 4), "n": len(y),
                         "auc_champ": round(auc([h["champ_score"] for h in heldout], y), 4),
                         "auc_chall": round(auc([h["chall_score"] for h in heldout], y), 4)}
    else:
        need = arm in cfg.get("require_approval_for_arms", ["kto", "dpo", "grpo"])
        g["approval"] = {"pass": not need, "status": "insufficient_data", "n": len(y), "required": need}

    hum = None
    if human:
        keys = [item_key(it, i) for i, it in enumerate(items)]
        lab = [(i, human[k]) for i, k in enumerate(keys) if k in human]
        order = sorted(jres, key=lambda k: (not jres[k]["trusted"], jres[k]["self_family"], -(jres[k]["agree"] or 0)))
        s = order[0] if order and votes.get(order[0]) else None
        f_all = votes[s] if s else None
        n_diff = sum(it["champ_out"].strip() != it["chall_out"].strip() for it in items)
        hum = EV.ppi_mean(f_all, [f_all[i] for i, _ in lab] if s else None, [v for _, v in lab], n_boot, seed,
                          rect_scale=n_diff / max(1, len(items)))
        hum["surrogate"] = s
    if hum and hum["n"] >= int(cfg.get("min_human_ab", 10)):
        g["human_ab"] = {"pass": hum["ub95"] >= 0.5, "value": round(hum["point"], 4), "lb95": round(hum["lb95"], 4),
                         "ub95": round(hum["ub95"], 4), "n": hum["n"], "surrogate": hum.get("surrogate"), "method": hum.get("method")}
    else:
        g["human_ab"] = {"pass": True, "status": "insufficient_data", "n": (hum or {}).get("n", 0)}

    q = EV.quality(cfg, jres, hum, g["approval"], g["grammar"])
    g["quality"] = {**q, "judges": jres}

    R.decision = "promote" if not R.failing else "reject"
    R.metrics = {"quality_source": q.get("source"), "provisional": q.get("provisional", False),
                 "guard_fail_rate": g["meaning_guard"]["value"], "judges": jres,
                 "clarity": {w: round(EV.mean([T.words_per_sentence(it[f"{w}_out"]) for it in golden]), 2) if golden else None
                             for w in ("champ", "chall")}}
    return R


def grpo_entry(n_labelled: int, rm_auc_newest_week: float | None, judge_rm_agreement: float | None = None,
               min_events: int = 300, min_auc: float = 0.70, min_agree: float = 0.65) -> tuple[bool, list[str]]:
    why = []
    if n_labelled < min_events:
        why.append(f"labelled events {n_labelled} < {min_events}")
    if rm_auc_newest_week is None or rm_auc_newest_week < min_auc:
        why.append(f"reward-model AUC on newest week {rm_auc_newest_week} < {min_auc}")
    if judge_rm_agreement is not None and judge_rm_agreement < min_agree:
        why.append(f"judge vs RM agreement {judge_rm_agreement} < {min_agree}")
    return not why, why
