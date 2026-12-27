import argparse
import datetime as dt
import functools
import json
import math
import re
import shutil
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

from . import metrics, store

from .align import diff_spans
from .textnorm import norm_words

TAU = 0.35
DELTA = 2.0
MAX_SUB_WORDS = 4
ESPEAK = shutil.which("espeak-ng") or shutil.which("espeak")


@functools.lru_cache(maxsize=20000)
def ipa(text: str) -> str:
    if not text.strip():
        return ""
    if ESPEAK:
        try:
            r = subprocess.run([ESPEAK, "-q", "--ipa", "-v", "en-us", text], capture_output=True, text=True, timeout=10)
            return re.sub(r"[ˈˌ\s_\-]", "", r.stdout)
        except (OSError, subprocess.TimeoutExpired):
            pass
    return sound_key(text)


def sound_key(text: str) -> str:
    t = re.sub(r"[^a-z]", "", text.lower())
    for a, b in (("ph", "f"), ("ck", "k"), ("sh", "S"), ("ch", "C"), ("th", "T"), ("qu", "kw"), ("x", "ks"), ("wh", "w"),
                 ("gh", "g"), ("kn", "n"), ("wr", "r")):
        t = t.replace(a, b)
    t = t.translate(str.maketrans("cqzvy", "kksfi"))
    t = re.sub(r"(.)\1+", r"\1", t)
    return t[:1] + re.sub(r"[aeiou]", "", t[1:]) if t else ""


def _lev(a, b) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


VOWELS = set("aeiouyæɑɒɔəɘɚɛɜɝɞɤɨɪʉʊʌʏøœɶɐ")


def _wlev(a: str, b: str) -> float:
    prev = [float(j) for j in range(len(b) + 1)]
    for i, ca in enumerate(a, 1):
        cur = [float(i)]
        for j, cb in enumerate(b, 1):
            sub = 0.0 if ca == cb else (0.5 if ca in VOWELS and cb in VOWELS else 1.0)
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + sub))
        prev = cur
    return prev[-1]


def phon_dist(heard: str, meant: str) -> float:
    a, b = ipa(heard).replace("ː", ""), ipa(meant).replace("ː", "")
    if not a and not b:
        return 0.0
    return _wlev(a, b) / max(len(a), len(b))


def spans_for(raw: str, final: str) -> list[dict]:
    a = [w for w in re.findall(r"\S+", raw or "")]
    b = [w for w in re.findall(r"\S+", final or "")]
    strip = lambda ws: [w.strip(".,!?;:\"'()[]") for w in ws]  # noqa: E731
    out = []
    for s in diff_spans(strip(a), strip(b), key=str.lower):
        heard, meant = " ".join(s.a), " ".join(s.b)
        if norm_words(heard) == norm_words(meant):
            cls = "normalisation"
        elif not s.a or not s.b:
            cls = "style"
        elif len(s.a) > MAX_SUB_WORDS or len(s.b) > MAX_SUB_WORDS:
            cls = "style"
        else:
            cls = "candidate"
        out.append({"heard": heard, "meant": meant, "a_start": s.a_start, "left": " ".join(s.left),
                    "right": " ".join(s.right), "align": cls})
    return out


def apply_span(raw: str, sp: dict) -> str:
    w = re.findall(r"\S+", raw)
    n = len(sp["heard"].split()) if sp["heard"] else 0
    return " ".join(w[: sp["a_start"]] + sp["meant"].split() + w[sp["a_start"] + n:])


def rule_a(sp: dict, tau: float = TAU, delta: float = DELTA) -> dict:
    if sp["align"] != "candidate":
        return {"core": sp["align"], "label": sp["align"]}
    phon_ok = sp.get("phon") is not None and sp["phon"] <= tau
    ac = sp.get("delta_ll")
    ac_ok = ac is not None and ac >= -delta
    vote_ok = bool(sp.get("vote"))
    if not phon_ok:
        core = "style"
    elif ac_ok or vote_ok:
        core = "asr_error"
    elif ac is None and sp.get("vote") is None:
        core = "uncertain"
    else:
        core = "style"
    label = core
    if core == "asr_error" and not (sp.get("cross_day") or sp.get("self_fix")):
        label = "uncertain"
    return {"core": core, "label": label}


def cross_day(spans: list[dict]) -> None:
    days = defaultdict(set)
    for s in spans:
        if s["align"] == "candidate":
            days[(" ".join(norm_words(s["heard"])), " ".join(norm_words(s["meant"])))].add((s.get("ts") or "")[:10])
    for s in spans:
        k = (" ".join(norm_words(s["heard"])), " ".join(norm_words(s["meant"])))
        s["cross_day"] = len(days.get(k, ())) >= 2


FEATS = ("phon", "delta_ll", "vote", "n_words", "len_ratio")


def feats(sp: dict) -> list[float]:
    nh, nm = max(1, len(sp["heard"].split())), max(1, len(sp["meant"].split()))
    return [1.0, sp.get("phon") if sp.get("phon") is not None else 1.0,
            max(-10.0, sp["delta_ll"]) if sp.get("delta_ll") is not None else -10.0,
            1.0 if sp.get("vote") else 0.0, float(nh + nm), min(nh, nm) / max(nh, nm)]


def fit_lr(X: list[list[float]], y: list[int], l2: float = 0.1, iters: int = 3000, lr: float = 0.1) -> list[float]:
    w = [0.0] * len(X[0])
    n = len(X)
    for _ in range(iters):
        g = [l2 * wi for wi in w]
        g[0] = 0.0
        for x, t in zip(X, y):
            z = sum(a * b for a, b in zip(w, x))
            p = 1 / (1 + math.exp(-max(-30, min(30, z))))
            for j, xj in enumerate(x):
                g[j] += (p - t) * xj / n
        w = [wi - lr * gi for wi, gi in zip(w, g)]
    return w


def predict_lr(w, sp) -> float:
    z = sum(a * b for a, b in zip(w, feats(sp)))
    return 1 / (1 + math.exp(-max(-30, min(30, z))))


def calibrate(spans: list[dict], labels: dict[str, str], target: float = 0.90) -> dict:
    rows = [(s, labels[s["span_id"]]) for s in spans if s["span_id"] in labels and labels[s["span_id"]] in "ESN"]
    y = [1 if lab == "E" else 0 for _, lab in rows]
    pa = [1 if rule_a(s)["core"] == "asr_error" else 0 for s, _ in rows]
    tp = sum(1 for p, t in zip(pa, y) if p and t)
    pp, pos = sum(pa), sum(y)
    lo, hi = metrics.wilson(tp, pp)
    out = {"n_labels": len(rows), "positives": pos,
           "rule_a": {"precision": tp / pp if pp else None, "wilson_lo": lo, "recall": tp / pos if pos else None,
                      "predicted": pp, "pass": bool(pp) and tp / pp >= target}}
    if len(rows) >= 20 and 0 < pos < len(rows):
        X = [feats(s) for s, _ in rows]
        scores = [0.0] * len(rows)
        for f in range(5):
            tr = [i for i in range(len(rows)) if i % 5 != f]
            w = fit_lr([X[i] for i in tr], [y[i] for i in tr])
            for i in range(len(rows)):
                if i % 5 == f:
                    scores[i] = predict_lr(w, rows[i][0])
        rec_a = out["rule_a"]["recall"] or 0
        best = None
        for th in sorted(set(scores), reverse=True):
            pred = [1 if s >= th else 0 for s in scores]
            tpb = sum(1 for p, t in zip(pred, y) if p and t)
            if pos and tpb / pos >= rec_a:
                best = (th, tpb, sum(pred)); break
        if best:
            th, tpb, ppb = best
            lo_b, _ = metrics.wilson(tpb, ppb)
            out["rule_b"] = {"threshold": th, "precision": tpb / ppb if ppb else None, "wilson_lo": lo_b,
                             "recall": tpb / pos, "pass": bool(ppb) and tpb / ppb >= target,
                             "weights": dict(zip(("bias",) + FEATS, fit_lr(X, y)))}
    return out


def utterances(r: Path) -> list[dict]:
    out = []
    for c in store.clips(r):
        if not c["linked"] or not c["raw"]:
            continue
        final = c.get("final_text")
        if c.get("decision") != "approve" or not final or final.strip() == c["raw"].strip():
            continue
        out.append(c)
    return out


def run(r: Path, acoustic=None, voter=None, self_fix_keys: set | None = None) -> list[dict]:
    spans = []
    for c in utterances(r):
        ap = store.audio_path(r, c["audio_ref"])
        vote_text = voter(ap) if voter and ap.exists() else None
        for i, sp in enumerate(spans_for(c["raw"], c["final_text"])):
            sp.update(span_id=f"{c['key']}:{i}", key=c["key"], ts=c["ts"], audio_ref=c["audio_ref"])
            sp["self_fix"] = c["key"] in (self_fix_keys or set())
            if sp["align"] == "candidate":
                sp["phon"] = round(phon_dist(sp["heard"], sp["meant"]), 4)
                if acoustic and ap.exists():
                    sp["delta_ll"] = acoustic(ap, c["raw"], apply_span(c["raw"], sp))
                if vote_text is not None:
                    vn = " " + " ".join(norm_words(vote_text)) + " "
                    sp["vote"] = (" " + " ".join(norm_words(sp["meant"])) + " ") in vn
            spans.append(sp)
    cross_day(spans)
    for sp in spans:
        sp.update({f"rule_a_{k}": v for k, v in rule_a(sp).items()})
    return spans


def main(argv=None):
    ap = argparse.ArgumentParser(description="Split rewriter fixes into ASR errors vs style (B4).")
    ap.add_argument("--root")
    ap.add_argument("--out", help="default <root>/data/asr/spans/spans-<date>.jsonl")
    ap.add_argument("--calibrate", action="store_true", help="report Rule A / Rule B precision on the hand labels")
    a = ap.parse_args(argv)
    r = store.root(a.root)
    if a.calibrate:
        sp = store.read_jsonl(r / "data/asr/spans/latest.jsonl")
        labels = {x["span_id"]: x["label"] for x in store.read_jsonl(r / "data/asr/span-labels.jsonl")}
        print(json.dumps(calibrate(sp, labels), indent=1))
        return 0
    spans = run(r)
    out = Path(a.out) if a.out else r / f"data/asr/spans/spans-{dt.date.today():%Y%m%d}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    for p in (out, r / "data/asr/spans/latest.jsonl"):
        p.write_text("".join(json.dumps(s, ensure_ascii=False) + "\n" for s in spans))
    by = defaultdict(int)
    for s in spans:
        by[s["rule_a_label"]] += 1
    print(f"spans {len(spans)}: {dict(by)} -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
