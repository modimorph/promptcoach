import argparse
import json
import sys
import urllib.request
from pathlib import Path

from . import store
from .textnorm import norm_words

LIVE_SYSTEM = "Rewrite the user's text as a clearer, tighter prompt. Keep the meaning. Keep the language. Output only the rewrite."


def hint_text(vocab: dict | None, k: int = 50, max_pairs: int = 20) -> str:
    terms = [t["term"] for t in (vocab or {}).get("terms", [])[:k]]
    pairs = [(m["heard"], m["meant"]) for m in (vocab or {}).get("mishear", [])[:max_pairs]]
    out = ["The user message was DICTATED. Speech recognition may have misheard some words: if a word makes no sense "
           "but sounds like a term below, write the term."]
    if terms:
        out.append("Spell these terms exactly like this: " + ", ".join(terms) + ".")
    if pairs:
        out.append("Known mishearings (heard -> meant): " + "; ".join(f"'{a}' -> '{b}'" for a, b in pairs) + ".")
    return "\n".join(out)


def system_with_hint(base: str, vocab: dict | None, k: int = 50) -> str:
    return base + "\n\n" + hint_text(vocab, k)


def rewrite(url: str, model: str, system: str, text: str, timeout: float = 60) -> str:
    body = {"model": model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": text}],
            "temperature": 0, "max_tokens": 1024, "stream": False, "chat_template_kwargs": {"enable_thinking": False}}
    req = urllib.request.Request(url.rstrip("/") + "/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())["choices"][0]["message"]["content"].strip()


def fixed(span: dict, rewrite_text: str) -> bool:
    m = " ".join(norm_words(span["meant"]))
    return bool(m) and f" {m} " in " " + " ".join(norm_words(rewrite_text)) + " "


def evaluate(items: list[dict], rw_base, rw_hint, missing_spans) -> dict:
    res = {"n_items": len(items), "n_spans": 0, "fixed_base": 0, "fixed_hint": 0, "guard_base": 0, "guard_hint": 0}
    for it in items:
        a, b = rw_base(it["text"]), rw_hint(it["text"])
        res["guard_base"] += bool(missing_spans(it["text"], a)); res["guard_hint"] += bool(missing_spans(it["text"], b))
        for s in it["spans"]:
            res["n_spans"] += 1; res["fixed_base"] += fixed(s, a); res["fixed_hint"] += fixed(s, b)
    n = max(1, res["n_spans"]); m = max(1, res["n_items"])
    res.update(fix_rate_base=res["fixed_base"] / n, fix_rate_hint=res["fixed_hint"] / n,
               guard_rate_base=res["guard_base"] / m, guard_rate_hint=res["guard_hint"] / m)
    res["pass"] = res["n_spans"] >= 30 and res["fix_rate_hint"] > res["fix_rate_base"] and \
        res["guard_rate_hint"] <= res["guard_rate_base"]
    return res


def items_from_labels(r: Path) -> list[dict]:
    spans = {s["span_id"]: s for s in store.read_jsonl(r / "data/asr/spans/latest.jsonl")}
    lab = {x["span_id"]: x["label"] for x in store.read_jsonl(r / "data/asr/span-labels.jsonl")}
    raw = {c["key"]: c["raw"] for c in store.clips(r)}
    by = {}
    for sid, l in lab.items():
        if l == "E" and sid in spans and spans[sid]["key"] in raw:
            by.setdefault(spans[sid]["key"], []).append(spans[sid])
    return [{"key": k, "text": raw[k], "spans": v} for k, v in by.items()]


def main(argv=None):
    ap = argparse.ArgumentParser(description="J1 arm: rewriter with vs without the dictation hint.")
    ap.add_argument("--root")
    ap.add_argument("--url", default="http://100.100.0.10:8085/v1")
    ap.add_argument("--model", default="coach")
    ap.add_argument("--k", type=int, default=50)
    ap.add_argument("--items", help="jsonl of {text, spans:[{meant}]} (default: from B4 labels E)")
    ap.add_argument("--show-hint", action="store_true")
    a = ap.parse_args(argv)
    r = store.root(a.root)
    vp = r / "asr/vocab/current.json"
    vocab = json.loads(vp.read_text()) if vp.exists() else None
    if a.show_hint:
        print(hint_text(vocab, a.k)); return 0
    sys.path.insert(0, str(r / "lab"))
    from coachlab.textops import missing_spans
    base = LIVE_SYSTEM
    items = store.read_jsonl(Path(a.items)) if a.items else items_from_labels(r)
    if not items:
        print("J1: no items (needs B4 hand labels with E spans)"); return 2
    hs = system_with_hint(base, vocab, a.k)
    res = evaluate(items, lambda t: rewrite(a.url, a.model, base, t), lambda t: rewrite(a.url, a.model, hs, t), missing_spans)
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
