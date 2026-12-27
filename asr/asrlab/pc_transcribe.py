import argparse
import json
import sys
import tempfile
from pathlib import Path

from . import audio as A, store
from .hfasr import DEFAULT_PATH, HFASR


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest"); ap.add_argument("out"); ap.add_argument("--adapter"); ap.add_argument("--hf-path", default=DEFAULT_PATH)
    ap.add_argument("--opus", action="store_true")
    ap.add_argument("--device", default="cuda"); ap.add_argument("--dtype", default="bfloat16"); ap.add_argument("-n", type=int, default=0)
    a = ap.parse_args(argv)
    man = Path(a.manifest)
    m = HFASR(a.hf_path, adapter=a.adapter, device=a.device, dtype=a.dtype)
    res = {}
    with tempfile.TemporaryDirectory() as td:
        rows = store.read_jsonl(man)
        for r in rows[: a.n or len(rows)]:
            p = Path(r["audio"]); p = p if p.is_absolute() else man.parent / p
            if a.opus:
                p = A.opus_roundtrip(p, Path(td) / (r["key"] + ".opus"))
            res[r["key"]] = m.transcribe_file(p, language="English")
    Path(a.out).write_text(json.dumps(res))
    print(f"{len(res)} clips -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
