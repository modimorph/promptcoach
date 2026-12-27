#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import baseline as K  # noqa: E402

ROOT, SETS, STATE, BOARD = K.ROOT, K.SETS, K.STATE, K.BOARD
SEED = 20261122
RESAMPLES = 4000


def stats():
    import importlib
    return importlib.import_module("stats")


def gap_row(a_items: list[float], b_items: list[float], blocks: list, a_total: float | None = None, b_total: float | None = None,
            n: int = RESAMPLES) -> dict:
    S = stats()
    ma = a_total if a_total is not None else sum(a_items) / len(a_items)
    mb = b_total if b_total is not None else sum(b_items) / len(b_items)
    gap = abs(mb - ma)
    delta, lo, hi = S.block_bootstrap(a_items, b_items, blocks, n=n, seed=SEED)
    half = S.ci_half(lo, hi)
    return {"seed1": ma, "seed2": mb, "gap": gap, "ci_lo": lo, "ci_hi": hi, "ci_half": half, "mde": S.mde(gap, half),
            "n_items": len(a_items), "n_blocks": len(set(blocks))}


def tts_items(ck: "K.Ckpt", texts: list[dict]) -> dict:
    out = {}
    for t in texts:
        r = ck.rows.get(t["id"])
        if r and not r.get("error"):
            out[t["id"]] = r
    return out


def tts_gap_metrics(r1: dict, r2: dict, refs: dict[str, str], n: int = RESAMPLES) -> dict:
    ids = sorted(set(r1) & set(r2))
    if len(ids) < 2:
        return {"status": "pending", "why": f"{len(ids)} paired items"}
    _, _m = K.asrlab()
    from asrlab.align import edit_counts
    from asrlab.textnorm import norm_words

    def werpair(r, i):
        c = edit_counts(norm_words(refs[i]), norm_words(r[i]["hyp"]))
        return (c["edits"], c["n_ref"])

    def sim(r, i):
        v = list(r[i]["sim"].values())
        return sum(v) / len(v)

    res = {"n_pairs": len(ids), "blocks": "each text is its own block (no session id exists for fixed texts)"}
    a = [werpair(r1, i) for i in ids]
    b = [werpair(r2, i) for i in ids]
    wa = sum(x[0] for x in a) / max(1, sum(x[1] for x in a))
    wb = sum(x[0] for x in b) / max(1, sum(x[1] for x in b))
    res["tts_wer"] = gap_row(a, b, ids, wa, wb, n)
    for key, f in (("ecapa_mean", sim), ("first_audio_mean_ms", lambda r, i: r[i]["first_ms"]), ("rtf", lambda r, i: r[i]["total_ms"] / 1e3 / max(1e-9, r[i]["audio_s"]))):
        res[key] = gap_row([f(r1, i) for i in ids], [f(r2, i) for i in ids], ids, n=n)
    for key, q in (("first_audio_p50_ms", 50), ("first_audio_p90_ms", 90)):
        p1 = K.pct([r1[i]["first_ms"] for i in ids], q)
        p2 = K.pct([r2[i]["first_ms"] for i in ids], q)
        row = gap_row([r1[i]["first_ms"] for i in ids], [r2[i]["first_ms"] for i in ids], ids, n=n)
        row.update(seed1=p1, seed2=p2, gap=abs(p2 - p1), mde=stats().mde(abs(p2 - p1), row["ci_half"]),
                   mde_basis="gap of the percentile; CI half-width of the mean paired difference (percentile CI undefined on 20 items)")
        res[key] = row
    return res


def run_tts(deadline, limit=None, tts=K.tts_call, asr=K.asr_call, embed=None, keep=None, ck_dir: Path = STATE) -> dict:
    out = {}
    for seed in ("aa1", "aa2"):
        out[seed] = K.stage_tts(seed, limit, deadline, ck_dir, tts=tts, asr=asr, embed=embed, keep=keep)
    gate = K.load_json(SETS / "tts_gate.json")
    texts = gate["texts"][:limit] if limit else gate["texts"]
    refs = {t["id"]: t["text"] for t in texts}
    r1 = tts_items(K.Ckpt(ck_dir / "baseline-naa1-tts.jsonl"), texts)
    r2 = tts_items(K.Ckpt(ck_dir / "baseline-naa2-tts.jsonl"), texts)
    return {"runs": {k: {kk: v for kk, v in o.items() if not isinstance(v, dict)} for k, o in out.items()},
            "metrics": tts_gap_metrics(r1, r2, refs), "complete": all(o.get("complete") for o in out.values())}


def seeded_train(seed: int, train_mod, **kw):
    orig_strict, orig_shuf = train_mod.pick_strict, train_mod.shuffled

    def strict(cls, required, **k):
        if "seed" in k:
            k["seed"] = seed
        return orig_strict(cls, required, **k)

    train_mod.pick_strict = strict
    train_mod.shuffled = lambda rows, s=7: orig_shuf(rows, seed)
    try:
        return train_mod.train(**kw)
    finally:
        train_mod.pick_strict, train_mod.shuffled = orig_strict, orig_shuf


def rw_gap_metrics(rows1: list[dict], rows2: list[dict], n: int = RESAMPLES) -> dict:
    blocks = [r["session"] for r in rows1]
    a1, a2 = K.rw_aggregate(rows1), K.rw_aggregate(rows2)
    res = {"n_items": len(rows1), "outputs_differ_rate": sum(1 for x, y in zip(rows1, rows2) if (x.get("out") or "") != (y.get("out") or "")) / max(1, len(rows1))}
    for key, f, tot in (("guard_fail_rate", lambda r: float(r["guard_fail"]), "guard_fail_rate"),
                        ("fidelity_violation_rate", lambda r: float(bool(r["viol"])), "fidelity_violation_rate"),
                        ("formal_words_per_item", lambda r: float(len(r["formal"])), None),
                        ("edit_ratio_mean", lambda r: float(r["edit"] or 0.0), "edit_ratio_mean")):
        res[key] = gap_row([f(r) for r in rows1], [f(r) for r in rows2], blocks, n=n)
    return res


def run_rw(deadline, data_dir: str | None, max_steps: int | None, ck_dir: Path = STATE, train_fn=None, gen_fn=None) -> dict:
    items = K.load_json(SETS / "rw_gate.json")["items"]
    ck = K.Ckpt(ck_dir / "aa-rw.jsonl")
    metas = {}
    for seed in (1, 2):
        if ck.has(f"train-{seed}"):
            metas[seed] = ck.rows[f"train-{seed}"]
            continue
        K.check_deadline(deadline)
        out = ck_dir / "aa-rw" / f"seed{seed}"
        meta = (train_fn or _real_train)(seed, out, data_dir, max_steps, deadline)
        ck.add(f"train-{seed}", **{k: meta[k] for k in ("adapter", "rows", "steps_done", "train_loss", "sec", "id") if k in meta})
        metas[seed] = ck.rows[f"train-{seed}"]
    K.check_deadline(deadline)
    if not ck.has("gen"):
        outs = (gen_fn or _real_gen)({s: metas[s]["adapter"] for s in (1, 2)}, items, deadline)
        ck.add("gen", outs={str(s): o for s, o in outs.items()})
    outs = ck.rows["gen"]["outs"]
    g = K.grader()
    rows = {}
    for s in ("1", "2"):
        rr = []
        for it, o in zip(items, outs[s]):
            txt = g["sg"].drop_overlap((it.get("prev") or "")[-120:], (o or "").split("\n")[0].strip().strip('"'))
            rr.append({"id": it["id"], "session": it["session"], "out": txt, **K.rw_score(it["src"], txt)})
        rows[s] = rr
    return {"train": {str(s): {k: v for k, v in metas[s].items() if k != "key"} for s in (1, 2)},
            "metrics": rw_gap_metrics(rows["1"], rows["2"]),
            "note": "trained on coach rows only (voice rows start night 2); scored with HF generate, greedy, voice prompt stream_light_v1"}


def _real_train(seed: int, out: Path, data_dir: str | None, max_steps: int | None, deadline) -> dict:
    os.environ.setdefault("COACH_OVERLAY", "/mnt/c/cluster/prompt-coach/lab/config.pc.toml")
    for d in ("/mnt/c/cluster/prompt-coach/lab", str(Path.home() / "cluster/prompt-coach/lab")):
        if (Path(d) / "coachlab").is_dir():
            sys.path.insert(0, d)
            break
    from coachlab import config as C, train as T
    cfg = C.load(None)
    if data_dir is None:
        base = Path(cfg["paths"]["data_dir"]) / "datasets"
        cands = sorted([p for p in base.iterdir() if (p / "sft.jsonl").exists()], key=lambda p: p.stat().st_mtime)
        if not cands:
            raise RuntimeError(f"no dataset with sft.jsonl under {base}")
        data_dir = str(cands[-1])
    dl = time.time() + 3600 if deadline is None else deadline.timestamp()
    return seeded_train(seed, T, arm="sft", data_dir=Path(data_dir), out_dir=out, cfg=cfg, deadline=dl, max_steps=max_steps, period=f"aa-seed{seed}")


def _real_gen(adapters: dict, items: list[dict], deadline) -> dict:
    os.environ.setdefault("COACH_OVERLAY", "/mnt/c/cluster/prompt-coach/lab/config.pc.toml")
    for d in ("/mnt/c/cluster/prompt-coach/lab", str(Path.home() / "cluster/prompt-coach/lab")):
        if (Path(d) / "coachlab").is_dir():
            sys.path.insert(0, d)
            break
    from coachlab import config as C, evalrun as E
    cfg = C.load(None)
    g = E.Gen(cfg["train"]["base_model"], {f"s{k}": v for k, v in adapters.items()})
    system = K.grader()["prompt"]
    inputs = [K.rw_user_message(it) for it in items]
    try:
        return {k: g.generate(f"s{k}", inputs, system, check=lambda: K.check_deadline(deadline)) for k in adapters}
    finally:
        g.close()


def run_asr() -> dict:
    gold = K.gold_items(None)
    if not gold:
        return {"status": "pending", "why": "dictation gold is empty (data/asr/gold.jsonl absent): no gate held-out to score two adapters on. "
                                            "Starts when the user has verified clips; may also run first on night 2."}
    return {"status": "pending", "why": f"{len(gold)} gold items exist but the ASR A/A trainer wiring (asrlab.train_lora, seeds 1 and 2) is not run on night 1"}


def write_aa(key: str, value: dict) -> None:
    K.merge_board(BOARD / "aa.json", key, value)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["tts", "rw", "asr", "report"])
    ap.add_argument("--deadline")
    ap.add_argument("--data")
    ap.add_argument("--max-steps", type=int)
    ap.add_argument("--limit", type=int)
    a = ap.parse_args(argv)
    deadline = K.parse_deadline(a.deadline)
    STATE.mkdir(parents=True, exist_ok=True)
    try:
        if a.what == "tts":
            res = run_tts(deadline, a.limit)
        elif a.what == "rw":
            res = run_rw(deadline, a.data, a.max_steps)
        elif a.what == "asr":
            res = run_asr()
        else:
            res = {"tts": run_tts(deadline, a.limit)}
    except K.Deadline:
        print("stopped at the deadline; checkpoints kept")
        return 0
    key = {"tts": "tts", "rw": "rewriter", "asr": "asr", "report": "tts"}[a.what]
    if a.limit:
        K.atomic_write(STATE / f"dryrun-aa-{a.what}.json", res)
    else:
        write_aa(key, res)
    brief = {k: (round(v, 5) if isinstance(v, float) else v) for k, v in (res.get("metrics") or res).items()
             if isinstance(v, (int, float, str)) or (isinstance(v, dict) and "mde" in v)}
    print(a.what, json.dumps({k: (v["mde"] if isinstance(v, dict) and "mde" in v else v) for k, v in brief.items()}, default=str)[:900])
    return 0


if __name__ == "__main__":
    sys.exit(main())
