import argparse
import json
import random
import sys
from pathlib import Path


def librispeech(root: Path) -> list[dict]:
    rows = []
    for tr in sorted(root.rglob("*.trans.txt")):
        for line in tr.read_text().splitlines():
            uid, _, text = line.partition(" ")
            f = tr.parent / f"{uid}.flac"
            if f.exists():
                rows.append({"key": uid, "audio": str(f), "text": text.strip().lower(), "speaker": uid.split("-")[0]})
    return rows


def sample(rows: list[dict], n: int, seed: int = 7) -> list[dict]:
    rng = random.Random(seed)
    rows = sorted(rows, key=lambda r: r["key"])
    return rows if n >= len(rows) else sorted(rng.sample(rows, n), key=lambda r: r["key"])


def split_by_speaker(rows: list[dict], frac: float = 0.5, seed: int = 7) -> tuple[list[dict], list[dict]]:
    sp = sorted({r["speaker"] for r in rows})
    random.Random(seed).shuffle(sp)
    a = set(sp[: max(1, int(len(sp) * frac))])
    return [r for r in rows if r["speaker"] in a], [r for r in rows if r["speaker"] not in a]


def write(rows: list[dict], out: Path) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build a LibriSpeech manifest (sampled, seeded).")
    ap.add_argument("librispeech_dir")
    ap.add_argument("out")
    ap.add_argument("-n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=7)
    a = ap.parse_args(argv)
    rows = sample(librispeech(Path(a.librispeech_dir)), a.n, a.seed)
    write(rows, Path(a.out))
    print(f"{len(rows)} rows -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
