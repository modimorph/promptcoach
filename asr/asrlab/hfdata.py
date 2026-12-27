import argparse
import io
import json
import random
import sys
from pathlib import Path

AUDIO_COLS = ("audio", "speech", "wav")
TEXT_COLS = ("text", "transcript", "transcription", "sentence", "normalized_text", "normalized_transcript")


def pick(cols, wanted):
    for w in wanted:
        if w in cols:
            return w
    return None


def build(ds: Path, out: Path, n: int = 200, seed: int = 7, split_hint: str = "test") -> dict:
    import pyarrow.parquet as pq
    files = sorted(ds.rglob("*.parquet"))
    if not files:
        raise SystemExit(f"no parquet files under {ds}")
    pref = [f for f in files if split_hint in f.as_posix()] or files
    rows = []
    for f in pref:
        t = pq.read_table(f)
        a, x = pick(t.column_names, AUDIO_COLS), pick(t.column_names, TEXT_COLS)
        if not a or not x:
            raise SystemExit(f"{f.name}: columns {t.column_names}: no audio/text column")
        for i, (au, tx) in enumerate(zip(t.column(a).to_pylist(), t.column(x).to_pylist())):
            if tx and au:
                rows.append((f"{f.stem}-{i:05d}", au, str(tx)))
    rng = random.Random(seed)
    rows = sorted(rng.sample(rows, min(n, len(rows))), key=lambda r: r[0])
    out.mkdir(parents=True, exist_ok=True)
    man = []
    for key, au, tx in rows:
        b = au.get("bytes") if isinstance(au, dict) else au
        ext = Path((au.get("path") if isinstance(au, dict) else None) or "a.wav").suffix or ".wav"
        p = out / f"{key}{ext}"
        p.write_bytes(b)
        man.append({"key": key, "audio": p.name, "text": tx, "speaker": key.split("-")[0]})
    (out / "manifest.jsonl").write_text("".join(json.dumps(m) + "\n" for m in man))
    return {"rows": len(man), "files": len(pref), "out": str(out / "manifest.jsonl")}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset"); ap.add_argument("out"); ap.add_argument("-n", type=int, default=200); ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args(argv)
    print(json.dumps(build(Path(a.dataset), Path(a.out), a.n, a.seed)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
