import argparse
import hashlib
import json
import sys
from pathlib import Path

from . import asrclient, metrics, store, vocab as V

BIAS_K = (20, 50, 100)
ORDERS = ("rank", "alpha")


def arms(vocab: dict | None) -> dict[str, dict]:
    a = {"base": {"language": "English"}, "lang_auto": {}}
    if vocab and vocab.get("terms"):
        for k in BIAS_K:
            for o in ORDERS:
                a[f"bias_k{k}_{o}"] = {"language": "English", "context": V.context_string(vocab, k, o)}
    return a


def load_set(r: Path, name: str) -> list[dict]:
    if name == "gold":
        g = store.gold(r)
        lock = store.heldout_lock(r)
        return [{"key": k, "audio": store.audio_path(r, g[k]["audio_ref"]), "ref": g[k]["gold"]}
                for k in sorted(lock["keys"]) if k in g and store.audio_path(r, g[k]["audio_ref"]).exists()]
    if name == "gold_all":
        g = store.gold(r)
        return [{"key": k, "audio": store.audio_path(r, v["audio_ref"]), "ref": v["gold"]} for k, v in sorted(g.items())
                if v["status"] != "unusable" and store.audio_path(r, v["audio_ref"]).exists()]
    man = r / f"data/asr/{name}/manifest.jsonl"
    return [{"key": x["key"], "audio": man.parent / x["audio"], "ref": x["text"]} for x in store.read_jsonl(man)]


def phash(params: dict, model: str) -> str:
    return hashlib.sha256(json.dumps([params, model, asrclient.CONTEXT_FIELD], sort_keys=True).encode()).hexdigest()[:12]


def run_arm(r: Path, set_name: str, items: list[dict], arm: str, params: dict, model: str, transcribe=None,
            idle=asrclient.wait_idle) -> dict[str, str]:
    transcribe = transcribe or asrclient.transcribe
    p = r / f"data/asr/evals/{set_name}/{arm}.jsonl"
    h = phash(params, model)
    have = {x["key"]: x["text"] for x in store.read_jsonl(p) if x.get("phash") == h}
    for it in items:
        if it["key"] in have:
            continue
        if idle and not idle():
            raise RuntimeError("Hammerspoon busy for 10 min: eval paused")
        out = transcribe(it["audio"], model=model, **params)
        store.append_jsonl(p, {"key": it["key"], "text": out["text"], "secs": out["secs"], "phash": h, "model": model})
        have[it["key"]] = out["text"]
    return have


def score(items: list[dict], hyps: dict[str, str], base: dict[str, str] | None, terms: list[str]) -> dict:
    keys = [it["key"] for it in items if it["key"] in hyps]
    refs = [it["ref"] for it in items if it["key"] in hyps]
    hy = [hyps[k] for k in keys]
    s = {"n": len(keys), "wer": metrics.wer(refs, hy), "cer": metrics.cer(refs, hy), **metrics.entity_scores(refs, hy, terms)}
    if base is not None and all(k in base for k in keys):
        s["vs_base"] = metrics.paired_bootstrap(refs, [base[k] for k in keys], hy)
    return s


def bias_gate(s: dict, base: dict, general: dict | None, general_base: dict | None, min_n: int = 50) -> dict:
    rows = {
        "n": s["n"] >= min_n,
        "wer_gain_lb_gt_0": bool(s.get("vs_base") and s["vs_base"]["lo"] is not None and s["vs_base"]["lo"] > 0),
        "entity_recall_up": (s["recall"] or 0) > (base["recall"] or 0) if s["recall"] is not None else False,
        "false_alarm_le_1pt": s["false_alarm"] - base["false_alarm"] <= 0.01,
        "general_wer_rise_le_0.3": (general is not None and general_base is not None
                                    and general["wer"] - general_base["wer"] <= 0.003),
    }
    return {"pass": all(rows.values()), "rows": rows, "failing": [k for k, v in rows.items() if not v]}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Run ASR eval arms through the live Mac server.")
    ap.add_argument("--root")
    ap.add_argument("--set", default="gold", help="gold | gold_all | synth | general | <dir under data/asr>")
    ap.add_argument("--arms", default="base,lang_auto,bias_k20_rank,bias_k50_rank,bias_k100_rank,bias_k20_alpha,"
                                       "bias_k50_alpha,bias_k100_alpha")
    ap.add_argument("--vocab", help="vocab json (default <root>/asr/vocab/current.json)")
    ap.add_argument("--model", help="default: STT_MODEL from init.lua")
    ap.add_argument("--general-set", default="general")
    ap.add_argument("--min-n", type=int, default=50)
    ap.add_argument("--out", help="report json path")
    a = ap.parse_args(argv)
    r = store.root(a.root)
    vp = Path(a.vocab) if a.vocab else r / "asr/vocab/current.json"
    vocab = json.loads(vp.read_text()) if vp.exists() else None
    terms = [t["term"] for t in (vocab or {"terms": []})["terms"][:100]]
    model = a.model or asrclient.live_model()
    all_arms = arms(vocab)
    want = [x for x in a.arms.split(",") if x in all_arms]
    items = load_set(r, a.set)
    if not items:
        print(f"set {a.set}: no items (gold needs user-verified held-out clips: coach asr-verify)")
        return 2
    res = {}
    for arm in want:
        res[arm] = run_arm(r, a.set, items, arm, all_arms[arm], model)
    gen_items = load_set(r, a.general_set) if a.general_set != a.set else []
    gen = {}
    if gen_items:
        for arm in want:
            gen[arm] = run_arm(r, a.general_set, gen_items, arm, all_arms[arm], model)
    rep = {"set": a.set, "n_items": len(items), "model": model, "context_field": asrclient.CONTEXT_FIELD, "arms": {}}
    base = score(items, res["base"], None, terms) if "base" in res else None
    gbase = score(gen_items, gen["base"], None, terms) if gen.get("base") else None
    for arm in want:
        s = score(items, res[arm], res.get("base"), terms)
        if gen.get(arm):
            s["general"] = score(gen_items, gen[arm], gen.get("base"), terms)
        if base and arm != "base":
            s["gate"] = bias_gate(s, base, s.get("general"), gbase, a.min_n)
        rep["arms"][arm] = s
    out = Path(a.out) if a.out else r / f"data/asr/evals/{a.set}/report.json"
    store.write_json(out, rep)
    print(f"set={a.set} n={len(items)} model={model} context_field={asrclient.CONTEXT_FIELD}")
    print(f"{'arm':<18}{'WER':>7}{'CER':>7}{'ent.rec':>9}{'FA':>7}  {'dWER (95% CI)':<24} gate")
    for arm, s in rep["arms"].items():
        vb = s.get("vs_base")
        ci = f"{vb['delta']:+.3f} [{vb['lo']:+.3f},{vb['hi']:+.3f}]" if vb and vb["delta"] is not None else "-"
        rec = "-" if s["recall"] is None else f"{s['recall']:.2f}"
        g = s.get("gate")
        print(f"{arm:<18}{s['wer']:>7.3f}{s['cer']:>7.3f}{rec:>9}{s['false_alarm']:>7.3f}  {ci:<24} "
              f"{'' if not g else ('PASS' if g['pass'] else 'fail: ' + ','.join(g['failing']))}")
    print(f"report: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
