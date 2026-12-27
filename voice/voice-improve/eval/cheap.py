#!/usr/bin/env python3
from __future__ import annotations

import argparse
import functools
import json
import os
import random
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import baseline as K  # noqa: E402

ROOT, SETS, STATE, BOARD = K.ROOT, K.SETS, K.STATE, K.BOARD
FEWSHOT_N = 5


def fewshot_pick(items: list[dict], salt: str, base_rows: dict | None = None, n: int = FEWSHOT_N) -> list[dict]:
    base_rows = base_rows or {}
    cands = []
    for it in items:
        if len(it["src"].split()) < 4:
            continue
        for source, out in (("old_out", (it.get("old_out") or "").strip()), ("baseline", ((base_rows.get(it["id"]) or {}).get("out") or "").strip())):
            if not out or out.strip() == it["src"].strip():
                continue
            sc = K.rw_score(it["src"], out)
            if sc["guard_fail"] or sc["viol"] or sc["formal"] or (sc["edit"] or 0) < 0.05:
                continue
            cands.append({"id": it["id"], "src": it["src"], "out": out, "source": source})
            break
    cands.sort(key=lambda c: (K.hash_bucket(c["id"], salt + ":fewshot"), c["id"]))
    return cands[:n]


def fewshot_block(examples: list[dict]) -> str:
    return "".join(f"NEW: {e['src']}\nOutput: {e['out']}\n" for e in examples)


def r0_prompt(base_prompt: str, examples: list[dict]) -> str:
    head, _, tail = base_prompt.rpartition("\n")
    return head + "\n" + fewshot_block(examples) + tail


def stage_r0(night: int, limit: int | None, deadline, ck_dir: Path, call=K.rw_call) -> dict:
    items = K.load_json(SETS / "rw_gate.json")["items"]
    salt = K.load_salt()
    bck0 = K.Ckpt(ck_dir / f"baseline-n{night}-rw.jsonl")
    ex = fewshot_pick(items, salt, bck0.rows)
    if len(ex) < FEWSHOT_N:
        return {"status": "pending", "why": f"only {len(ex)} usable few-shot examples in the gate set"}
    ex_ids = {e["id"] for e in ex}
    todo = [i for i in items if i["id"] not in ex_ids]
    todo = todo[:limit] if limit else todo
    system = r0_prompt(K.grader()["prompt"], ex)
    ck = K.Ckpt(ck_dir / f"cheap-n{night}-r0.jsonl")
    complete = True
    for it in todo:
        if ck.has(it["id"]):
            continue
        try:
            K.check_deadline(deadline)
        except K.Deadline:
            complete = False
            break
        r = K.rw_generate(it, call=call, system=system)
        ck.add(it["id"], session=it["session"], **r)
    rows = [ck.rows[i["id"]] for i in todo if i["id"] in ck.rows]
    out = K.rw_aggregate(rows)
    bck = bck0
    same = [bck.rows[i["id"]] for i in todo if i["id"] in bck.rows]
    out.update(arm="R0 few-shot (5 examples)", examples=[{"id": e["id"], "source": e["source"]} for e in ex], n_planned=len(todo),
               complete=complete and len(rows) == len(todo),
               champion_same_items=K.rw_aggregate(same) if same else {"n": 0},
               example_source="the model's own guard-passing outputs (the user's edits do not exist yet)")
    return out


def vocab_context(k: int = 20) -> str | None:
    for d in K.ASRLAB_DIRS:
        v = Path(d) / "vocab" / "current.json" if d else None
        if v and v.exists():
            K.asrlab()
            from asrlab import vocab as V
            return V.context_string(json.loads(v.read_text()), k, "rank")
    return None


def _asr_arm(name: str, items: list[dict], ck: "K.Ckpt", context: str | None, deadline, call, load, root) -> tuple[list[dict], bool]:
    c = functools.partial(call, context=context) if context else call
    complete = True
    for it in items:
        if ck.has(it["id"]):
            continue
        try:
            K.check_deadline(deadline)
        except K.Deadline:
            complete = False
            break
        try:
            r = K.asr_item(it, call=c, load=load, root=root)
        except Exception as e:
            ck.add(it["id"], error=repr(e)[:80], hyp="", secs=0.0, audio_s=0.0)
            continue
        ck.add(it["id"], **r)
    rows = [{"id": i["id"], **ck.rows[i["id"]]} for i in items if i["id"] in ck.rows and not ck.rows[i["id"]].get("error")]
    return rows, complete


def stage_a0(night: int, limit: int | None, deadline, ck_dir: Path, call=K.asr_call, load=K.read_audio_16k, root=None) -> dict:
    ctx = vocab_context(20)
    if not ctx:
        return {"status": "pending", "why": "asr/vocab/current.json not found"}
    out = {"arm": "A0 word-list biasing (top 20 terms, rank order)", "context_terms": len(ctx.split(",")), "sets": {}}
    for name, fname in (("noreg_voxpopuli", "asr_noreg_voxpopuli.json"), ("noreg_earnings22", "asr_noreg_earnings22.json"),
                        ("probe_en_dictation", "asr_probe_dictation.json")):
        items = K.load_json(SETS / fname)["items"]
        items = items[:limit] if limit else items
        refs = {i["id"]: i["ref"] for i in items}
        ck_a0 = K.Ckpt(ck_dir / f"cheap-n{night}-a0-{name}.jsonl")
        rows, comp = _asr_arm(name, items, ck_a0, ctx, deadline, call, load, root)
        agg = K.asr_aggregate(rows, refs)
        if name.startswith("noreg"):
            bck = K.Ckpt(ck_dir / f"baseline-n{night}-asr-{name}.jsonl")
            brows = [{"id": i["id"], **bck.rows[i["id"]]} for i in items if i["id"] in bck.rows and not bck.rows[i["id"]].get("error")]
        else:
            ck_b = K.Ckpt(ck_dir / f"cheap-n{night}-a0base-{name}.jsonl")
            brows, comp_b = _asr_arm(name, items, ck_b, None, deadline, call, load, root)
            comp = comp and comp_b
        agg.update(n_planned=len(items), complete=comp and len(rows) == len(items), champion_same_items=K.asr_aggregate(brows, refs))
        out["sets"][name] = agg
    out["note"] = "his dictation gold is empty today: the A0 effect on the user's speech is untested"
    return out


def stage_t0(night: int, limit: int | None, deadline, ck_dir: Path, states_dir: Path | None = None) -> dict:
    states_dir = states_dir or (K.KEEP / "t0")
    cands = sorted(states_dir.glob("cand_*.safetensors")) if states_dir.exists() else []
    if len(cands) < 10:
        return {"status": "pending", "why": f"{len(cands)} of 10 candidate voice states in {states_dir}: Pocket cloning weights are on the Mac only; "
                                           "run `cheap.py t0-refs` (cuts 10 random refs) and build the states there (needs the user's call: a Mac CPU job)"}
    return {"status": "pending", "why": "selection run not implemented before the states exist (needs the in-process Pocket engine; see V8)"}


def cmd_t0_refs(a) -> int:
    sys.path.insert(0, str(ROOT / "eval"))
    import build_sets as B
    salt = B.load_salt()[0]
    man = json.loads((ROOT / "eval/locked/MANIFEST.json").read_text())
    bad = set(man["refs_never_from"])
    srcs = [p for p in sorted(B.COACH_AUDIO.glob("*/*.opus")) if p.stem not in bad and p.stem not in ("u-5e9d3866-51fb-47a8-b9a1-6459e97afa89", "u-6e7db564-cced-43c5-8a55-4ddd90b67b6e", "405D41D4-434D-45CB-AA44-0827F0714CD6")]
    rng = random.Random(int(B.sha256_bytes((salt + ":t0").encode())[:8], 16))
    outdir = ROOT / "data/day0/t0"
    n = 0
    tries = 0
    while n < 10 and tries < 200:
        tries += 1
        p = rng.choice(srcs)
        x, sr = B.decode_wav24(p)
        dur = len(x) / sr
        want = rng.uniform(15, 25)
        if dur < want + 1:
            continue
        start = rng.uniform(0, dur - want)
        B.to_flac(p, outdir / f"ref_{n:02d}.flac", start, want)
        n += 1
    print(f"t0 refs cut: {n} (sources allowed: {len(srcs)})")
    return 0 if n == 10 else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd")
    r = sub.add_parser("t0-refs"); r.set_defaults(fn=cmd_t0_refs)
    ap.add_argument("--night", type=int, default=1)
    ap.add_argument("--deadline")
    ap.add_argument("--only", default="r0,a0,t0")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args(argv)
    if getattr(a, "fn", None):
        return a.fn(a)
    deadline = K.parse_deadline(a.deadline)
    STATE.mkdir(parents=True, exist_ok=True)
    res = {}
    only = a.only.split(",")
    if "r0" in only:
        res["R0"] = stage_r0(a.night, a.limit, deadline, STATE)
    if "a0" in only:
        res["A0"] = stage_a0(a.night, a.limit, deadline, STATE)
    if "t0" in only:
        res["T0"] = stage_t0(a.night, a.limit, deadline, STATE)
    for k, v in res.items():
        print(k, json.dumps({kk: (round(vv, 4) if isinstance(vv, float) else vv) for kk, vv in v.items() if not isinstance(vv, (dict, list))}))
    if a.limit:
        K.atomic_write(STATE / f"dryrun-cheap-{K.now().strftime('%H%M%S')}.json", res)
    else:
        cur = K.load_json(BOARD / "baselines.json").get("cheap", {}) if (BOARD / "baselines.json").exists() else {}
        cur.update(res)
        K.merge_board(BOARD / "baselines.json", "cheap", cur)
        print("wrote", BOARD / "baselines.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
