import argparse
import json
import sys
import tempfile
from pathlib import Path

from . import audio as A, metrics, store


def run(rows: list[dict], transcribe, workdir: Path, log=print) -> dict:
    raw_h, opus_h, refs = [], [], []
    for i, r in enumerate(rows):
        src = Path(r["audio"])
        op = A.opus_roundtrip(src, workdir / f"{r['key']}.opus")
        raw_h.append(transcribe(src)); opus_h.append(transcribe(op)); refs.append(r["text"])
        if (i + 1) % 25 == 0:
            log(f"  {i + 1}/{len(rows)}")
    bs = metrics.paired_bootstrap(refs, raw_h, opus_h)
    return {"n": len(rows), "wer_raw": metrics.wer(refs, raw_h), "wer_opus": metrics.wer(refs, opus_h),
            "cost_points": 100 * (metrics.wer(refs, opus_h) - metrics.wer(refs, raw_h)),
            "ci_points": [-100 * bs["hi"], -100 * bs["lo"]] if bs["n"] else None,
            "pass_lt_0.5": bs["n"] > 0 and -100 * bs["lo"] < 0.5,
            "hyps": [{"key": r["key"], "raw": a, "opus": b} for r, a, b in zip(rows, raw_h, opus_h)]}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest")
    ap.add_argument("--backend", choices=["hf", "mac"], default="hf")
    ap.add_argument("--hf-path")
    ap.add_argument("-n", type=int, default=200)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    man = Path(a.manifest)
    rows = store.read_jsonl(man)[: a.n]
    for r in rows:
        if not Path(r["audio"]).is_absolute():
            r["audio"] = str(man.parent / r["audio"])
    if a.backend == "hf":
        from .hfasr import HFASR, DEFAULT_PATH
        m = HFASR(a.hf_path or DEFAULT_PATH)
        tr = lambda p: m.transcribe_file(p, language="English")  # noqa: E731
    else:
        from . import asrclient
        tr = lambda p: asrclient.transcribe(Path(p), language="English")["text"]  # noqa: E731
    with tempfile.TemporaryDirectory() as td:
        res = run(rows, tr, Path(td))
    res["backend"] = a.backend
    store.write_json(Path(a.out), res)
    print(json.dumps({k: v for k, v in res.items() if k != "hyps"}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
