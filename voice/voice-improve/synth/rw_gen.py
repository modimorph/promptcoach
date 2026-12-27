from __future__ import annotations

import difflib
import random

from . import common as C

FILLERS = ["um", "uh", "like", "you know", "I mean", "so", "well", "kind of", "basically", "okay"]
HOMOPHONES = {"their": "there", "there": "their", "to": "too", "too": "to", "your": "you're", "its": "it's", "write": "right",
              "right": "write", "no": "know", "know": "no", "four": "for", "for": "four", "two": "to", "by": "buy",
              "hear": "here", "here": "hear", "whether": "weather", "then": "than", "than": "then", "new": "knew"}
BAND = (0.05, 0.5)


def no_word_dropped(orig: str, variant: str) -> bool:
    a, b = orig.split(), variant.split()
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if op == "delete" or (op == "replace" and (i2 - i1) > (j2 - j1)):
            return False
    return len(b) >= len(a)


def typo(w: str, rng: random.Random) -> str:
    core = w.strip(".,;:!?")
    if len(core) < 4 or not core.isalpha():
        return w
    i = rng.randrange(1, len(core) - 1)
    mode = rng.choice(["swap", "double", "sub"])
    if mode == "swap":
        t = core[:i] + core[i + 1] + core[i] + core[i + 2:]
    elif mode == "double":
        t = core[:i] + core[i] + core[i:]
    else:
        t = core[:i] + rng.choice("aeiou") + core[i + 1:]
    return w.replace(core, t, 1)


def perturb(text: str, rng: random.Random, n_ops: int = 2) -> str:
    toks = text.split()
    if not toks:
        return text
    for _ in range(n_ops):
        op = rng.choice(["filler", "repeat", "false_start", "homophone", "typo"])
        i = rng.randrange(len(toks))
        if op == "filler":
            toks.insert(i, rng.choice(FILLERS))
        elif op == "repeat":
            toks.insert(i, toks[i])
        elif op == "false_start":
            j = min(len(toks) - 1, i + 1)
            frag = toks[j][: max(1, len(toks[j]) // 2)] + "-"
            toks[i:i] = [frag] if len(toks) > 1 else []
        elif op == "homophone":
            for k in range(len(toks)):
                kk = (i + k) % len(toks)
                lw = toks[kk].lower().strip(".,;:!?")
                if lw in HOMOPHONES:
                    toks[kk] = toks[kk].lower().replace(lw, HOMOPHONES[lw])
                    break
        else:
            toks[i] = typo(toks[i], rng)
    return " ".join(toks)


def default_scorer(src: str, out: str) -> dict:
    from eval import baseline
    return baseline.rw_score(src, out)


def check_variant(variant: str, target: str, scorer=default_scorer, band=BAND) -> tuple[bool, str, dict]:
    s = scorer(variant, target)
    if s["viol"]:
        return False, "fidelity", s
    if s["guard_fail"]:
        return False, "guard", s
    e = s["edit"]
    if e is None or not (band[0] <= e <= band[1]):
        return False, "band", s
    return True, "", s


def make_variant(real: dict, rng: random.Random, scorer=default_scorer, band=BAND, tries: int = 6,
                 paraphrase=None, temperature: float = 0.7) -> tuple[dict | None, str]:
    cands = []
    if paraphrase is not None:
        try:
            p = paraphrase(real["input"], temperature)
            if p and p != real["input"]:
                cands.append(("paraphrase", p))
        except Exception:  # noqa: BLE001
            pass
    cands += [("perturb", perturb(real["input"], rng, rng.choice([1, 2, 3]))) for _ in range(tries)]
    reason = "no_candidate"
    for kind, v in cands:
        if v == real["input"]:
            continue
        if not no_word_dropped(real["input"], v):
            reason = "dropped_word"
            continue
        ok, why, s = check_variant(v, real["target"], scorer, band)
        if ok:
            return {"id": f"syn-rw-{C.text_sha(real['id'] + v)[:12]}", "source_id": real["id"], "kind": kind,
                    "input": v, "target": real["target"], "edit": s["edit"], "synthetic": True, "fidelity": "pass"}, ""
        reason = why
    return None, reason


def make_batch(reals: list[dict], seed: int = 5, scorer=default_scorer, band=BAND, paraphrase=None) -> tuple[list[dict], dict]:
    rng = random.Random(seed)
    rows, reasons = [], {}
    for r in reals:
        row, why = make_variant(r, rng, scorer, band, paraphrase=paraphrase)
        if row:
            rows.append(row)
        else:
            reasons[why] = reasons.get(why, 0) + 1
    n = len(reals)
    return rows, {"n_real": n, "n_variants": len(rows), "fidelity_pass_rate": round(len(rows) / n, 4) if n else 0.0,
                  "drop_reasons": reasons, "band": list(band), "paraphrase": paraphrase is not None}
