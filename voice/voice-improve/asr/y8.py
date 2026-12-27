#!/usr/bin/env python3
'Y8: does the live stream engine move to the PC? Measures only; switching the engine is a later step after a pass.'
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path
from typing import Callable

VI = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(VI))
from eval import gate as G  # noqa: E402
from eval import stats as S  # noqa: E402

ENGINES = ("apple_speechtranscriber", "pc_qwen3_asr")
BASE, CAND = ENGINES


def collect(engine_fn: Callable[[str], str], recordings: dict[str, tuple[str, float]], clock=time.monotonic) -> dict:
    out = {}
    for rid, (path, eos_s) in recordings.items():
        t0 = clock()
        text = engine_fn(path)
        out[rid] = {"text": text, "lag_ms": max(0.0, ((clock() - t0) - eos_s) * 1000.0)}
    return out


def score(refs: dict[str, str], results: dict, proto: dict) -> dict:
    y8 = proto["y8"]
    sha = proto["textnorm"]["sha256"]
    ids = sorted(set(refs) & set.intersection(*(set(results.get(e, {})) for e in ENGINES)))
    table = {"engines": {}, "ids": ids, "n_recordings_required": y8["n_recordings"]}
    for e in ENGINES:
        rows = [results[e][i] for i in ids]
        if not ids:
            table["engines"][e] = {"n": 0}
            continue
        cnt = S.wer_counts([refs[i] for i in ids], [r["text"] for r in rows], sha)
        edits, nref = sum(c[0] for c in cnt), sum(c[1] for c in cnt)
        lags = [float(r["lag_ms"]) for r in rows]
        table["engines"][e] = {"n": len(ids), "edits": edits, "ref_words": nref, "wer": edits / nref if nref else math.nan,
                               "lag_p50_ms": S.percentile(lags, 50), "lag_p90_ms": S.percentile(lags, 90),
                               "counts": [list(c) for c in cnt], "lags_ms": lags}
    return table


def verdict(table: dict, proto: dict) -> dict:
    y8, a, b = proto["y8"], table["engines"][BASE], table["engines"][CAND]
    n = min(a.get("n", 0), b.get("n", 0))
    lines = [{"rule": "recordings_scored_on_both", "value": n, "limit": y8["n_recordings"], "pass": n >= y8["n_recordings"]}]
    names = (("wer", "wer_pc_minus_apple", y8["wer_max_worse"]),
             ("median_lag", "lag_p50_pc_minus_apple_ms", y8["median_lag_max_worse_ms"]),
             ("p90_lag", "lag_p90_pc_minus_apple_ms", y8["p90_lag_max_worse_ms"]))
    if n < y8["n_recordings"]:
        d = {"pass": False, "rules": {}}
        diffs = {}
    else:
        pick = lambda e: {"counts": [tuple(c) for c in e["counts"]], "lags_ms": e["lags_ms"]}      # noqa: E731
        d = G.y8_decide(pick(a), pick(b), proto)
        diffs = {"wer": d["wer_pc"] - d["wer_apple"], "median_lag": d["median_ms_pc"] - d["median_ms_apple"],
                 "p90_lag": d["p90_ms_pc"] - d["p90_ms_apple"]}
    for key, label, limit in names:
        lines.append({"rule": label, "value": diffs.get(key), "limit": limit, "pass": bool(d["rules"].get(key, False))})
    return {"pass": bool(d["pass"]) and lines[0]["pass"], "lines": lines}


def render(table: dict, v: dict) -> str:
    out = [f"Y8: {len(table['ids'])} recordings scored (need {table['n_recordings_required']})",
           f"{'engine':26s} {'n':>3s} {'WER':>8s} {'lag p50 ms':>11s} {'lag p90 ms':>11s}"]
    for e in ENGINES:
        r = table["engines"][e]
        if not r.get("n"):
            out.append(f"{e:26s} {0:3d} {'-':>8s} {'-':>11s} {'-':>11s}")
        else:
            out.append(f"{e:26s} {r['n']:3d} {r['wer']:8.4f} {r['lag_p50_ms']:11.0f} {r['lag_p90_ms']:11.0f}")
    out.append("rule                         value      limit   result")
    for x in v["lines"]:
        val = "-" if x["value"] is None else f"{x['value']:.4f}" if abs(x["limit"]) < 1 else f"{x['value']:.0f}"
        lim = f"{x['limit']:.4f}" if abs(x["limit"]) < 1 else f"{x['limit']:.0f}"
        out.append(f"{x['rule']:28s} {val:>8s} {lim:>10s}   {'PASS' if x['pass'] else 'FAIL'}")
    out.append("Y8 " + ("PASS" if v["pass"] else "FAIL") + " (measure only; the engine is not switched)")
    return "\n".join(out)


def run(refs_path: Path, results_path: Path, out_path: Path | None = None) -> dict:
    proto = G.load_protocol()
    table = score(json.loads(refs_path.read_text()), json.loads(results_path.read_text()), proto)
    v = verdict(table, proto)
    print(render(table, v))
    if out_path:
        out_path.write_text(json.dumps({"table": table, "verdict": v}, indent=1))
    return v


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--refs", required=True, type=Path)
    ap.add_argument("--results", required=True, type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    return 0 if run(a.refs, a.results, a.out)["pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
