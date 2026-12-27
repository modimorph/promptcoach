from __future__ import annotations

import difflib
import re

WORD = re.compile(r"\w+|[^\w\s]")
PROTECTED = [re.compile(r"`[^`\n]+`"), re.compile(r"https?://\S+"),
             re.compile(r"(?:~|\.{1,2})?/(?:[\w.@-]+/)*[\w.@-]+"), re.compile(r"(?<!\w)--?[a-zA-Z][\w-]*")]
PREAMBLE = re.compile(r"^\s*(sure|certainly|of course|here(?:'s| is| are)|i (?:will|can|'ll)|okay|ok,)\b", re.I)


def words(s: str) -> list[str]:
    return WORD.findall(s.lower())


def edit_ratio(a: str, b: str) -> float:
    wa, wb = words(a), words(b)
    if not wa and not wb:
        return 0.0
    return 1.0 - difflib.SequenceMatcher(None, wa, wb, autojunk=False).ratio()


def len_ratio(a: str, b: str) -> float:
    return (len(b) + 1) / (len(a) + 1)


def protected_spans(s: str) -> list[str]:
    out = []
    for rx in PROTECTED:
        out += [m.group(0).rstrip(".,;:)") for m in rx.finditer(s)]
    return [x for x in out if len(x) > 2]


def missing_spans(original: str, rewrite: str) -> list[str]:
    return [s for s in protected_spans(original) if s not in rewrite]


def unchanged(a: str, b: str, tol: float = 0.0) -> bool:
    return edit_ratio(a, b) <= tol


def words_per_sentence(s: str) -> float:
    sents = [x for x in re.split(r"(?<=[.!?])\s+|\n+", s.strip()) if re.search(r"\w", x)]
    return len(re.findall(r"\w+", s)) / max(1, len(sents))
