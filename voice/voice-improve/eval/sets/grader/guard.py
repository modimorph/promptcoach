import difflib
import os
import re

FILLERS = {"um", "uh", "erm", "er", "ah", "eh", "hmm", "mm", "uhm"}
NEG = {"not", "no", "never", "nothing", "nobody", "none", "nor", "cannot", "without",
       "don", "dont", "doesn", "didn", "isn", "wasn", "aren", "weren", "couldn", "shouldn", "wouldn", "haven", "hasn"}
NUMW = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
        "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
        "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
        "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100, "thousand": 1000, "half": 0.5,
        "first": 1, "second": 2, "third": 3}
STOP = set("""a an the and or but so if then than that this these those it its it's i me my we us our you your he him his
she her they them their is am are was were be been being do does did done have has had having will would shall should
can could may might must to of in on at by for with from as about into over after before up down out off just very
really also too only maybe please okay ok well yes yeah oh there here what which who whom when where why how all any
some more most much many one let let's lets i'm we're you're they're don't doesn't didn't isn't aren't wasn't weren't
won't can't couldn't shouldn't wouldn't i've we've i'll we'll it'll that's there's going get got go""".split())
META = re.compile(r"^(here is|here's|rewritten|rewrite|sure[,!]|phrase:|output:|the phrase)", re.I)
WORD = re.compile(r"[A-Za-z][A-Za-z']*|\d+(?:[.,:]\d+)*%?")


def words(s):
    return [w.lower() for w in WORD.findall(s)]


def stem(w):
    w = w.lower().strip("'")
    for suf in ("ing", "ed", "es", "s", "ly"):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            return w[: -len(suf)]
    return w


def numbers(s):
    out = []
    for w in words(s):
        if w[0].isdigit():
            out.append(re.sub(r"[^\d.]", "", w.replace(",", "")))
        elif w in NUMW:
            out.append(str(NUMW[w]))
    return sorted(out)


def negated(s):
    ws = words(s)
    return any(w in NEG or w.endswith("n't") for w in ws)


def _common():
    try:
        return {w.strip() for w in open(os.environ.get("VI_DICT", "/usr/share/dict/words")) if w[:1].islower()}
    except OSError:
        return set()


COMMON = _common()


def names(s):
    out = set()
    for lead, w in re.findall(r"(^|[.!?]\s+|\s)([A-Z][a-z]+)", s):
        lw = w.lower()
        if lw in STOP or lw in NUMW:
            continue
        if (lead.strip() == "" and lead != "") or lw not in COMMON:
            out.add(lw)
    return out


def edit_ratio(a, b):
    wa, wb = words(a), words(b)
    if not wa:
        return 1.0
    return 1.0 - difflib.SequenceMatcher(None, wa, wb).ratio()


def clean_raw(s):
    toks = s.split()
    out = []
    for t in toks:
        core = re.sub(r"[^\w']", "", t).lower()
        if core in FILLERS:
            continue
        if out and re.sub(r"[^\w']", "", out[-1]).lower() == core and core:
            continue
        out.append(t)
    s = " ".join(out).strip(" ,")
    if not s:
        return ""
    s = s[0].upper() + s[1:]
    if s[-1] not in ".?!":
        s += "."
    return s


def check(raw, out, cfg=None):
    cfg = cfg or {}
    out = out.strip()
    if not out:
        return False, "empty"
    if META.search(out) or "\n" in out:
        return False, "meta"
    if numbers(raw) != numbers(out):
        return False, "numbers"
    if negated(raw) != negated(out):
        return False, "negation"
    if ("?" in raw) != ("?" in out):
        return False, "question"
    if not names(raw) <= names(out) | {w.lower() for w in words(out)}:
        return False, "names"
    wr, wo = words(raw), words(out)
    ratio = len(wo) / max(1, len(wr))
    if not (cfg.get("len_min", 0.5) <= ratio <= cfg.get("len_max", 1.5)):
        return False, f"length {ratio:.2f}"
    raw_stems = {stem(w) for w in wr}
    content = [w for w in wo if w not in STOP and not w[0].isdigit()]
    new = [w for w in content if stem(w) not in raw_stems]
    if len(new) > max(cfg.get("new_abs", 2), cfg.get("new_frac", 0.34) * len(content)):
        return False, "new words: " + ",".join(new[:4])
    er = edit_ratio(raw, out)
    if er > cfg.get("edit_max", 0.6):
        return False, f"edit {er:.2f}"
    return True, ""
