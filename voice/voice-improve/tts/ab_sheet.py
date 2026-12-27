from __future__ import annotations

import csv
import json
import os
import random
from pathlib import Path

import numpy as np

N_PAIRS = 10


def _write_wav(path: Path, wav, sr: int) -> None:
    import soundfile as sf
    sf.write(str(path), np.asarray(wav, dtype=np.float32), int(sr), subtype="PCM_16")


def _atomic_json(path: Path, obj) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1))
    os.replace(tmp, path)


def build_sheet(champ_audio: dict, chall_audio: dict, out_dir, n: int = N_PAIRS, seed: int = 0) -> dict:
    ids = sorted(set(champ_audio) & set(chall_audio), key=str)
    if len(ids) < n:
        raise ValueError(f"{len(ids)} shared texts < {n} pairs")
    rng = random.Random(seed)
    chosen = sorted(rng.sample(ids, n), key=str)
    rng.shuffle(chosen)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rows, key = [], {}
    for i, tid in enumerate(chosen, 1):
        pid = f"pair_{i:02d}"
        chall_is_a = rng.random() < 0.5
        a, b = (chall_audio[tid], champ_audio[tid]) if chall_is_a else (champ_audio[tid], chall_audio[tid])
        _write_wav(out / f"{pid}_a.wav", *a)
        _write_wav(out / f"{pid}_b.wav", *b)
        rows.append({"pair": pid, "a": f"{pid}_a.wav", "b": f"{pid}_b.wav", "pick": ""})
        key[pid] = {"challenger": "A" if chall_is_a else "B", "text_id": tid}
    with open(out / "sheet.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["pair", "a", "b", "pick"])
        w.writeheader()
        w.writerows(rows)
    _atomic_json(out / "key.json", {"seed": seed, "pairs": key})
    return {"sheet": str(out / "sheet.csv"), "key": str(out / "key.json"), "n": n}


def build_from_synth(syn, champ_state, chall_state, texts, out_dir, n: int = N_PAIRS, seed: int = 0) -> dict:
    def gen(state):
        return {i: syn.generate(state, t)[:2] for i, t in enumerate(texts)}
    return build_sheet(gen(champ_state), gen(chall_state), out_dir, n=n, seed=seed)


def tally(sheet_csv, key_json) -> dict:
    key = json.loads(Path(key_json).read_text())["pairs"]
    k = n = 0
    with open(sheet_csv, newline="") as f:
        for r in csv.DictReader(f):
            p = (r.get("pick") or "").strip().upper()
            if p not in ("A", "B") or r["pair"] not in key:
                continue
            n += 1
            k += p == key[r["pair"]]["challenger"]
    return {"k": k, "n": n}
