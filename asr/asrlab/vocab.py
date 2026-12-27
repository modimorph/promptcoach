import argparse
import datetime as dt
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from . import store
from .align import diff_spans
from .textnorm import norm_words

TOKEN = re.compile(r"(?<![\w/.@'\u2019-])([A-Za-z][A-Za-z0-9]*(?:[-.][A-Za-z0-9]+)*)(?![\w/@'\u2019])")
HEX = re.compile(r"^[0-9a-f]{7,}$", re.I)
SUFFIXES = ("'s", "s", "es", "ed", "ing", "er", "ers", "ly", "d")
HALF_LIFE_DAYS = 14
_DICT = None
_WORDS = None


def dict_words() -> set[str]:
    global _WORDS
    if _WORDS is None:
        english()
    return _WORDS


def english() -> set[str]:
    global _DICT, _WORDS
    if _DICT is None:
        words = set()
        for p in (str(Path(__file__).with_name("data") / "words.txt"),):
            try:
                words |= {w.strip().lower() for w in Path(p).read_text(errors="ignore").splitlines() if w.strip()
                          and not w[0].isupper()}
            except OSError:
                pass
        _WORDS = set(words)
        tok = Path(__file__).with_name("data") / "common_tokens.txt"
        if tok.exists():
            words |= set(tok.read_text().split())
        _DICT = words or {"the", "a", "and"}
    return _DICT


def common(w: str) -> bool:
    lw = w.lower()
    d = english()
    if lw in d:
        return True
    for s in SUFFIXES:
        if lw.endswith(s) and len(lw) - len(s) >= 2:
            stem = lw[: -len(s)]
            if stem in d or stem + "e" in d or (len(stem) > 3 and stem[-1] == stem[-2] and stem[:-1] in d):
                return True
    return False


def is_term(tok: str, sentence_start: bool) -> bool:
    if len(tok) < 3 or len(tok) > 30 or HEX.match(tok) or tok.isdigit():
        return False
    if any(c.isdigit() for c in tok) and any(c.isalpha() for c in tok):
        return True
    if tok.lower() in ("http", "https", "www", "com"):
        return False
    if "." in tok:
        return False
    if "-" in tok:
        return not all(p.lower() in dict_words() for p in tok.split("-") if p)
    if any(c.isupper() for c in tok[1:]) and any(c.islower() for c in tok):
        return True
    if tok.isupper():
        return 2 <= len(tok) <= 8 and not common(tok)
    if tok[0].isupper() and not sentence_start:
        return not common(tok)
    return len(tok) >= 4 and not common(tok)


def terms_in(text: str) -> list[str]:
    out = []
    for m in TOKEN.finditer(text or ""):
        tok = m.group(1).rstrip(".-")
        pre = text[: m.start()].rstrip()
        start = (not pre) or pre[-1] in ".!?\n:"
        if is_term(tok, start):
            out.append(tok)
    return out


_BUCKETS = None


def _lev(a: str, b: str, cap: int) -> int:
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        if min(cur) > cap:
            return cap + 1
        prev = cur
    return prev[-1]


def looks_like_typo(tok: str) -> bool:
    global _BUCKETS
    w = tok.lower()
    if not w.isalpha() or len(w) < 6 or tok != w:
        return False
    if _BUCKETS is None:
        _BUCKETS = defaultdict(list)
        for c in english():
            if c.isalpha() and len(c) >= 4:
                _BUCKETS[c[0]].append(c)
    cap = 2 if len(w) >= 8 else 1
    return any(_lev(w, c, cap) <= cap for c in _BUCKETS.get(w[0], ()) if abs(len(c) - len(w)) <= cap)


def _age_days(ts: str | None, now: dt.datetime) -> float:
    if not ts:
        return 30.0
    try:
        t = dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
        return max(0.0, (now - t.astimezone()).total_seconds() / 86400)
    except ValueError:
        return 30.0


def build(prompts: list[dict], gold: dict[str, dict] | None = None, now: dt.datetime | None = None,
          min_count: int = 2, manual: list[str] | None = None) -> dict:
    now = now or dt.datetime.now().astimezone()
    score, count, last, casing, src = Counter(), Counter(), {}, defaultdict(Counter), defaultdict(set)
    for p in prompts:
        w = math.exp(-math.log(2) * _age_days(p.get("ts"), now) / HALF_LIFE_DAYS)
        for t in terms_in(p.get("text", "")):
            k = t.lower()
            score[k] += w; count[k] += 1; casing[k][t] += 1; src[k].add("prompts")
            if (p.get("ts") or "") > last.get(k, ""):
                last[k] = p.get("ts") or ""
    mishear = Counter()
    for g in (gold or {}).values():
        if g.get("status") != "corrected":
            continue
        a, b = g["stt_raw"].split(), g["gold"].split()
        for s in diff_spans([x.strip(".,!?;:") for x in a], [x.strip(".,!?;:") for x in b]):
            if s.a and s.b and norm_words(" ".join(s.a)) != norm_words(" ".join(s.b)):
                mishear[(" ".join(s.a), " ".join(s.b))] += 1
            for t in s.b:
                if is_term(t, False):
                    k = t.lower()
                    score[k] += 3.0; count[k] += 1; casing[k][t] += 3; src[k].add("gold")
                    last[k] = max(last.get(k, ""), g.get("verified_at") or "")
    for t in manual or []:
        k = t.lower(); score[k] += 100.0; count[k] += 1; casing[k][t] += 100; src[k].add("manual")
    rows = []
    for k, s in score.items():
        if count[k] < min_count and not (src[k] & {"gold", "manual"}):
            continue
        if count[k] < 10 and not (src[k] & {"gold", "manual"}) and looks_like_typo(casing[k].most_common(1)[0][0]):
            continue
        rows.append({"term": casing[k].most_common(1)[0][0], "count": count[k], "score": round(s, 4),
                     "last_seen": last.get(k), "sources": sorted(src[k])})
    rows.sort(key=lambda x: (-x["score"], x["term"].lower()))
    return {"built": now.isoformat(timespec="seconds"), "n_prompts": len(prompts), "terms": rows,
            "mishear": [{"heard": a, "meant": b, "n": n} for (a, b), n in mishear.most_common()]}


def context_string(vocab: dict, k: int, order: str = "rank") -> str:
    terms = [t["term"] for t in vocab["terms"][:k]]
    if order == "alpha":
        terms = sorted(terms, key=str.lower)
    return ", ".join(terms)


def diff_lists(old: dict | None, new: dict, k: int = 100) -> dict:
    a = {t["term"].lower() for t in (old or {"terms": []})["terms"][:k]}
    b = {t["term"].lower() for t in new["terms"][:k]}
    return {"added": len(b - a), "removed": len(a - b)}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build the personal word list (asr/vocab/vocab-YYYYMMDD.json + current.json).")
    ap.add_argument("--root")
    ap.add_argument("--out", help="default: <root>/asr/vocab")
    ap.add_argument("--show", type=int, default=0, help="print the top N terms")
    a = ap.parse_args(argv)
    r = store.root(a.root)
    prompts = store.read_jsonl(r / "data/clean/prompts.jsonl") or store.read_jsonl(r / "data/harvest/prompts.jsonl")
    manual_p = r / "data/asr/vocab-manual.txt"
    manual = [l.strip() for l in manual_p.read_text().splitlines() if l.strip()] if manual_p.exists() else []
    v = build(prompts, store.gold(r), manual=manual)
    out = Path(a.out) if a.out else r / "asr/vocab"
    cur = out / "current.json"
    import json
    oldv = json.loads(cur.read_text()) if cur.exists() else None
    v["diff"] = diff_lists(oldv, v)
    store.write_json(out / f"vocab-{dt.date.today():%Y%m%d}.json", v)
    store.write_json(cur, v)
    print(f"vocab: {len(v['terms'])} terms from {v['n_prompts']} prompts, mishear pairs {len(v['mishear'])}, "
          f"top-100 change +{v['diff']['added']} -{v['diff']['removed']} -> {cur}")
    for t in v["terms"][: a.show]:
        print(f"  {t['term']:<28} n={t['count']:<4} score={t['score']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
