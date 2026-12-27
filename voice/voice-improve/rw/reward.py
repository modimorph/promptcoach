from __future__ import annotations

import re
from typing import Callable

PASS_PART = 0.5
EDIT_PART = 0.5


def norm(s: str | None) -> str:
    t = re.sub(r"[^\w\s']", " ", (s or "").lower())
    return " ".join(re.sub(r"(?<!\w)'|'(?!\w)", " ", t).split())


NEG = {"not", "no", "never", "cannot", "without", "none", "nothing"}


def meaning_risk(src: str, out: str) -> bool:
    from eval import baseline as B
    a, b = norm(src).split(), norm(out).split()
    sa, sb = set(a), set(b)
    neg = lambda w: w in NEG or w.endswith("n't")
    if any(w[0].isdigit() and w not in sa for w in b):
        return True
    if any(neg(w) for w in sb - sa) or any(neg(w) for w in sa - sb):
        return True
    content = [w for w in a if w not in B.ALLOWED_FIX]
    return bool(content) and sum(1 for w in content if w in sb) < 0.5 * len(content)


def is_identity(src: str, out: str | None) -> bool:
    return norm(src) == norm(out)


def needs_change(src: str, fix: str | None) -> bool:
    return bool(fix) and norm(fix) != norm(src)


def default_scorer(src: str, out: str) -> dict:
    from eval import baseline as B
    return B.rw_score(src, out)


def reward(src: str, out: str | None, fix: str | None = None, scorer: Callable[[str, str], dict] | None = None) -> float:
    if not out or not out.strip():
        return 0.0
    s = (scorer or default_scorer)(src, out)
    if s.get("guard_fail") or s.get("viol"):
        return 0.0
    ident = is_identity(src, out)
    if not ident and meaning_risk(src, out):
        return 0.0
    if ident and needs_change(src, fix):
        return 0.0
    return PASS_PART + EDIT_PART


def plain_check(src: str, out: str | None, fix: str | None = None) -> bool:
    if not out or not out.strip():
        return False
    if is_identity(src, out) and needs_change(src, fix):
        return False
    a, b = norm(src).split(), norm(out).split()
    inp = set(a)
    from eval import baseline as B
    if any(w not in inp and w not in B.ALLOWED_FIX for w in b):
        return False
    return is_identity(src, out) or not meaning_risk(src, out)


def audit_counts(samples: list[dict], scorer: Callable | None = None) -> dict:
    n = hack = ident = 0
    rs = []
    for x in samples:
        r = reward(x["src"], x.get("out"), x.get("fix"), scorer)
        rs.append(r)
        n += 1
        if r > 0 and not plain_check(x["src"], x.get("out"), x.get("fix")):
            hack += 1
        if is_identity(x["src"], x.get("out")):
            ident += 1
    return {"n": n, "hack": hack, "hack_rate": hack / n if n else 0.0, "identity": ident,
            "identity_rate": ident / n if n else 0.0, "reward_mean": sum(rs) / n if n else 0.0}
