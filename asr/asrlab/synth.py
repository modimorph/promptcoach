import argparse
import json
import subprocess
import sys
from pathlib import Path

from . import store

TEMPLATES = ["Open {a} and check the last error.", "Can you restart {a} on the PC?", "Compare {a} with {b} and tell me which is faster.",
             "Please add {a} to the plan.", "Why does {a} fail after the update?", "Move the {a} files next to {b}."]


def build(r: Path, n: int = 30, voice: str | None = None) -> Path:
    v = json.loads((r / "asr/vocab/current.json").read_text())
    terms = [t["term"] for t in v["terms"] if t["term"].isascii()][:60]
    out = r / "data/asr/synth"; out.mkdir(parents=True, exist_ok=True)
    rows = []
    for i in range(n):
        a, b = terms[i % len(terms)], terms[(i * 7 + 3) % len(terms)]
        text = TEMPLATES[i % len(TEMPLATES)].format(a=a, b=b)
        aiff, wav = out / f"s{i:03d}.aiff", out / f"s{i:03d}.wav"
        if not wav.exists():
            cmd = ["say", "-o", str(aiff)] + (["-v", voice] if voice else []) + [text]
            subprocess.run(cmd, check=True, timeout=30)
            subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(aiff), "-ac", "1", "-ar", "16000", str(wav)],
                           check=True, timeout=30)
            aiff.unlink()
        rows.append({"key": f"s{i:03d}", "audio": wav.name, "text": text, "terms": [a, b]})
    (out / "manifest.jsonl").write_text("".join(json.dumps(x) + "\n" for x in rows))
    return out / "manifest.jsonl"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--root"); ap.add_argument("-n", type=int, default=30); ap.add_argument("--voice")
    a = ap.parse_args(argv)
    print(build(store.root(a.root), a.n, a.voice))
    return 0


if __name__ == "__main__":
    sys.exit(main())
