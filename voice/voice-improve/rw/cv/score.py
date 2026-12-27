from __future__ import annotations

import math
import random

from rw import common as C
from rw import judge as J

SEED_FORMAL = {"utilize", "utilise", "commence", "terminate", "endeavor", "endeavour", "ascertain", "subsequently", "regarding",
               "purchase", "assist", "obtain", "approximately", "additional", "demonstrate", "facilitate", "sufficient", "require"}


def _base():
    C.add_paths()
    from eval import baseline as B
    return B


def formal_list(extra: set[str] | None = None) -> set[str]:
    B = _base()
    return {w.lower() for w in B.grader()["rw_guard"].FORMAL} | SEED_FORMAL | {w.lower() for w in (extra or set())}


def formal_swaps(src: str, out: str, formal: set[str]) -> list[str]:
    rg = _base().grader()["rw_guard"]
    a, b = set(rg.toks(src)), rg.toks(out)
    return sorted({w for w in b if w in formal and w not in a})


def own_word_keep(src: str, out: str) -> float | None:
    g = _base().grader()["rw_guard"]
    own = [w for w in g.toks(src) if w not in g.STOP]
    if not own:
        return None
    kept = set(g.toks(out))
    return sum(any(g.same(w, k) for k in kept) for w in own) / len(own)


def edit_distance(a: list[str], b: list[str]) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def edit_to_ref(out: str, ref: str) -> float | None:
    r, o = ref.lower().split(), out.lower().split()
    return edit_distance(o, r) / max(1, len(r)) if r else None


def perplexity(pairs: list[tuple[str, str]], nll_fn) -> float | None:
    tot = n = 0
    for s, o in pairs:
        a, b = nll_fn(s, o)
        tot, n = tot + a, n + b
    return math.exp(tot / n) if n else None


def meaning_kept(pairs: list[tuple[str, str]], ask) -> dict:
    ok = k = 0
    for s, o in pairs:
        system, user = J.build_prompt(s, o)
        try:
            v, _ = J.parse_verdict(ask(system, user))
        except Exception:
            v = "CHANGED"
        k += 1
        ok += v == "KEPT"
    return {"k": k, "kept": ok, "rate": ok / k if k else None}


def score_arm(items: list[dict], outs: dict, formal: set[str], refs: dict | None = None, nll_fn=None, ask=None) -> dict:
    B = _base()
    rows, pp = [], []
    for it in items:
        o = outs.get(it["id"])
        sc = B.rw_score(it["src"], o)
        row = {"id": it["id"], "session": it.get("session"), "guard_fail": sc["guard_fail"], "viol": bool(sc["viol"]), "has_out": bool(o)}
        if o:
            sw = formal_swaps(it["src"], o, formal)
            row.update(swap=len(sw) > 0, keep=own_word_keep(it["src"], o),
                       edit_ref=edit_to_ref(o, refs[it["id"]]) if refs and it["id"] in refs else None)
            pp.append((it["src"], o))
        rows.append(row)
    with_out = [r for r in rows if r["has_out"]]
    m = lambda xs: (sum(xs) / len(xs)) if xs else None
    res = {"n": len(rows), "n_out": len(with_out),
           "formal_swap_rate": m([r["swap"] for r in with_out]),
           "own_keep": m([r["keep"] for r in with_out if r["keep"] is not None]),
           "edit_ref": m([r["edit_ref"] for r in with_out if r["edit_ref"] is not None]),
           "guard_fail_rate": m([r["guard_fail"] for r in rows]), "fidelity_viol_rate": m([r["viol"] for r in rows]),
           "ppl": perplexity(pp, nll_fn) if nll_fn else None,
           "meaning_kept": meaning_kept(pp, ask)["rate"] if ask else None}
    return {"summary": res, "rows": rows}


PLAIN = {"use": "utilize", "start": "commence", "end": "terminate", "try": "endeavor", "check": "ascertain", "later": "subsequently",
         "about": "regarding", "buy": "purchase", "help": "assist", "get": "obtain", "roughly": "approximately", "more": "additional",
         "show": "demonstrate", "enough": "sufficient", "need": "require"}


def thin(items: list[dict], min_items: int = 30, plain: dict | None = None) -> dict:
    rg = _base().grader()["rw_guard"]
    pl = set(plain or PLAIN)
    n = sum(1 for it in items if pl & set(rg.toks(it["src"])))
    return {"eligible": n, "thin": n < min_items}


def swap_ci(base_rows: list[dict], arm_rows: list[dict], n: int = 2000, seed: int = 7) -> tuple[float, float, float] | None:
    a = {r["id"]: r for r in base_rows if r["has_out"] and "swap" in r}
    b = {r["id"]: r for r in arm_rows if r["has_out"] and "swap" in r}
    ids = sorted(set(a) & set(b))
    if not ids:
        return None
    blocks: dict = {}
    for i in ids:
        blocks.setdefault(a[i]["session"], []).append((float(a[i]["swap"]), float(b[i]["swap"])))
    keys = list(blocks)

    def rel(sel):
        x = sum(p[0] for k in sel for p in blocks[k])
        y = sum(p[1] for k in sel for p in blocks[k])
        return None if x == 0 else (y - x) / x

    d = rel(keys)
    if d is None:
        return None
    rng = random.Random(seed)
    ds = sorted(v for v in (rel([rng.choice(keys) for _ in keys]) for _ in range(n)) if v is not None)
    return d, ds[int(0.025 * (len(ds) - 1))], ds[int(0.975 * (len(ds) - 1))]


def pass_rule(base: dict, arm: dict, ab_lb: float | None, veto: float = 0.97) -> dict:
    why = []
    b, a = base["formal_swap_rate"], arm["formal_swap_rate"]
    swap_ok = b is not None and a is not None and b > 0 and (b - a) / b >= 1 / 3 - 1e-9
    if not swap_ok:
        why.append("swap<1/3")
    ppl_ok = base.get("ppl") is not None and arm.get("ppl") is not None and arm["ppl"] <= base["ppl"] * 1.10
    if not ppl_ok:
        why.append("ppl")
    mk_ok = arm.get("meaning_kept") is not None and arm["meaning_kept"] >= veto
    if not mk_ok:
        why.append("meaning")
    keep_ok = arm.get("own_keep") is not None and base.get("own_keep") is not None and arm["own_keep"] >= base["own_keep"]
    if not keep_ok:
        why.append("own_keep")
    gf_ok = arm["guard_fail_rate"] <= base["guard_fail_rate"] and arm["fidelity_viol_rate"] <= base["fidelity_viol_rate"]
    if not gf_ok:
        why.append("guard/fidelity")
    ab_ok = ab_lb is not None and ab_lb > 0.5
    if not ab_ok:
        why.append("ab pending" if ab_lb is None else "ab<=0.5")
    return {"auto_ok": swap_ok and ppl_ok and mk_ok and keep_ok and gf_ok, "ab_ok": ab_ok,
            "passed": swap_ok and ppl_ok and mk_ok and keep_ok and gf_ok and ab_ok, "why": why}


def verdict(arms: dict, ab_lb: dict, prompt_arm: str = "prompt") -> dict:
    base = arms["lora"]
    res = {k: pass_rule(base, arms[k], ab_lb.get(k)) for k in arms if k.startswith("v")}
    pr = pass_rule(base, arms[prompt_arm], None) if prompt_arm in arms else {"auto_ok": False}
    best = [k for k, v in res.items() if v["passed"]]
    if pr["auto_ok"]:
        out = "FAIL: prompt-only does as well" if not best else "PASS-but-prompt-matches: prompt is free, prompt wins"
    elif best:
        out = f"PASS at {best}"
    elif all(v["why"] and v["why"] == ["ab pending"] for v in res.values() if v["auto_ok"]) and any(v["auto_ok"] for v in res.values()):
        out = "PENDING: automatic part passes, A/B not yet judged"
    else:
        out = "FAIL"
    return {"verdict": out, "per_scale": res, "prompt_auto_ok": pr["auto_ok"]}


def arm_table(arms: dict) -> str:
    f = lambda v, p=3: "-" if v is None else f"{v:.{p}f}"
    lines = ["| arm | n_out | formal-swap | own-keep | edit-to-ref | ppl | meaning | guard-fail | fid-viol |", "|---|---|---|---|---|---|---|---|---|"]
    for k, s in arms.items():
        lines.append(f"| {k} | {s['n_out']}/{s['n']} | {f(s['formal_swap_rate'])} | {f(s['own_keep'])} | {f(s['edit_ref'])} | "
                     f"{f(s['ppl'], 2)} | {f(s['meaning_kept'])} | {f(s['guard_fail_rate'])} | {f(s['fidelity_viol_rate'])} |")
    return "\n".join(lines)


def results_line(date: str, arm: str, mix: str, metrics: str, verdict_: str, issues: str = "-", nxt: str = "-") -> str:
    return f"| {date} | rewriter | {arm} | {mix} | {metrics} | {verdict_} | {issues} | {nxt} |"
