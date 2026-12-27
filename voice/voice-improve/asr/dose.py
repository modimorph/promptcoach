#!/usr/bin/env python3
'V7b dose curve: A1 (decoder), A3 (encoder+decoder) and A2 (C-pool control) at 25 / 50 / 100 % of the labelled minutes.'
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

VI = Path(__file__).resolve().parent.parent
ASR_DIR = Path.home() / "cluster/prompt-coach/asr"
for p in (str(VI), str(ASR_DIR), "/mnt/c/cluster/prompt-coach/asr"):
    if p not in sys.path:
        sys.path.insert(0, p)
from eval import gate as G  # noqa: E402
from eval import stats as S  # noqa: E402

ARMS = ("A1", "A3", "A2")
DOSES = (25, 50, 100)


def rows_from_scores(champ: dict, chall: dict, proto: dict) -> dict:
    cu = {u["id"]: u for u in champ.get("utts", [])}
    pairs = [(cu[u["id"]], u) for u in chall.get("utts", []) if u["id"] in cu]
    row = {"n_utts": len(pairs), "wer_champ": champ.get("wer_dictation_gold"), "wer_chall": chall.get("wer_dictation_gold"),
           "rel": None, "ci_lo": None, "ci_hi": None, "n_blocks": 0,
           "noreg_earnings22": chall.get("wer_noreg_earnings22"), "noreg_voxpopuli": chall.get("wer_noreg_voxpopuli")}
    if pairs:
        b = proto["bootstrap"]
        r = S.wer_rel([(a["edits"], a["n_ref"]) for a, _ in pairs], [(c["edits"], c["n_ref"]) for _, c in pairs],
                      [c["session"] for _, c in pairs], n=b["resamples"], seed=b["seed"], alpha=b["alpha"])
        row.update(rel=r["rel"], ci_lo=r["lo"], ci_hi=r["hi"], n_blocks=r["n_blocks"])
    return row


def table(rows: list[dict]) -> str:
    f = lambda x, p=4: "-" if x is None else f"{x:.{p}f}"      # noqa: E731
    out = [f"{'arm':4s} {'dose%':>5s} {'real min':>8s} {'pool min':>8s} {'n utt':>5s} {'WER base':>8s} {'WER arm':>8s} "
           f"{'rel':>7s} {'95% CI':>17s}  verdict"]
    for x in rows:
        m, w = x.get("data_mix") or {}, x.get("wer") or {}
        ci = "-" if w.get("ci_lo") is None else f"[{w['ci_lo']:+.3f},{w['ci_hi']:+.3f}]"
        out.append(f"{x['arm']:4s} {x['dose_pct']:5.0f} {f(m.get('real_min_used'), 1):>8s} {f(m.get('pool_min_used'), 1):>8s} "
                   f"{w.get('n_utts', 0):5d} {f(w.get('wer_champ')):>8s} {f(w.get('wer_chall')):>8s} "
                   f"{f(w.get('rel'), 3):>7s} {ci:>17s}  {x.get('verdict')}")
    return "\n".join(out)


def run(root: Path, arms=ARMS, doses=DOSES, seed: int = 7, log: Path | None = None) -> list[dict]:
    from asrlab import nightly as N
    proto = G.load_protocol()
    rows = []
    for arm in arms:
        for dose in doses:
            scores = {}

            def ev(vi, r, adapter, pr, items, _s=scores):
                s = N.pc_evaluate(vi, r, adapter, pr, items)
                _s["chall" if "champ" in _s else "champ"] = s
                return s
            rec = N.voice_cycle(root, VI, arm=arm, dose=dose, seed=seed, evaluator=ev)
            row = {"arm": arm, "dose_pct": dose, "verdict": rec.get("verdict"), "data_mix": rec.get("data_mix"),
                   "failing": rec.get("failing"), "train": rec.get("train"),
                   "wer": rows_from_scores(scores["champ"], scores["chall"], proto) if len(scores) == 2 else None}
            rows.append(row)
            if log:
                with open(log, "a") as f:
                    f.write(json.dumps(row) + "\n")
    print(table(rows))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", required=True, type=Path)
    ap.add_argument("--arms", default=",".join(ARMS))
    ap.add_argument("--doses", default=",".join(map(str, DOSES)))
    ap.add_argument("--log", type=Path)
    a = ap.parse_args(argv)
    run(a.root, a.arms.split(","), [float(x) for x in a.doses.split(",")], log=a.log)
    return 0


if __name__ == "__main__":
    sys.exit(main())
