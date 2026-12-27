#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import sys
from pathlib import Path

import numpy as np

from eval import gate as G

from . import audio as A
from . import cutter, scorer, speaker, synth as synth_mod

ROOT = Path(__file__).resolve().parent.parent
CHAMPION = ROOT / "tts" / "champion.json"
DECISIONS = ROOT / "state" / "decisions"
AA_PATH = ROOT / "board" / "aa.json"


def load_texts(sets_dir: Path = cutter.SETS, n: int | None = None) -> list[str]:
    d = json.loads((Path(sets_dir) / "tts_gate.json").read_text())
    t = [x["text"] if isinstance(x, dict) else x for x in d["texts"]]
    return t[:n] if n else t


def gate_clip_ids(sets_dir: Path = cutter.SETS) -> list[str]:
    d = json.loads((Path(sets_dir) / "tts_gate.json").read_text())
    return [c["id"] for c in d["clips"]]


def rank_by_selector(cands, embedder) -> list[tuple[object, float]]:
    embs = [embedder.embed(c.wav) for c in cands]
    sess = np.array([c.session for c in cands])
    rows = []
    for i, c in enumerate(cands):
        other = [embs[j] for j in range(len(cands)) if sess[j] != c.session] or [e for j, e in enumerate(embs) if j != i]
        if not other:
            rows.append((c, 0.0))
            continue
        cen = speaker._unit(np.mean(other, axis=0))
        rows.append((c, round(float(speaker._unit(embs[i]) @ cen), 6)))
    return sorted(rows, key=lambda r: (-r[1], -r[0].snr_db, r[0].id))


def t0_pick(cands, n: int, seed: int):
    rng = random.Random(seed)
    pool = sorted(cands, key=lambda c: c.id)
    return rng.sample(pool, min(n, len(pool)))


def load_champion(path: Path = CHAMPION) -> dict | None:
    try:
        d = json.loads(Path(path).read_text())
    except (FileNotFoundError, ValueError):
        return None
    return d if isinstance(d.get("scores"), dict) else None


def load_aa(path: Path = AA_PATH) -> dict | None:
    try:
        d = json.loads(Path(path).read_text())
    except (FileNotFoundError, ValueError):
        return None
    return d.get("tts") if isinstance(d, dict) else None


def run(a) -> dict:
    today = a.date or dt.date.today().strftime("%Y%m%d")
    st: dict = {}
    cands = cutter.cut_all(stats=st)
    if len(cands) < 2:
        raise SystemExit(f"only {len(cands)} candidates after the cutter: {st}")
    smoke = a.embedder == "mfcc" or a.synth in ("ref", "smoke")
    if smoke and not a.smoke_ok:
        raise SystemExit("smoke backends need --smoke-ok (their results are never decisions)")
    sel = speaker.MfccEmbedder() if a.embedder == "mfcc" else speaker.selector()
    emb2 = speaker.MfccEmbedder() if a.embedder == "mfcc" else speaker.scorer(a.embedder)
    if emb2.name == sel.name and not smoke:
        raise SystemExit("the scorer must be a different model from the selector")
    syn = synth_mod.make(a.synth)
    texts = load_texts(n=a.n_texts)
    gids = gate_clip_ids()
    gate_embs = {i: emb2.embed(A.load16(cutter.DAY0 / "clips" / f"{i}.flac")) for i in gids}

    def score(c):
        state = syn.voice_state(c.wav, c.id)
        return scorer.score_voice(scorer.synth_audio(syn, state, texts), texts, gate_embs, emb2)

    ranked = rank_by_selector(cands, sel)
    top = ranked[: a.k]
    t0c = t0_pick(cands, 10, int(today))
    rows = {"challengers": [], "t0_random": []}
    for c, s in top:
        rows["challengers"].append({**c.row(), "selector": sel.name,"selector_score": s, **score(c)})
    for c in t0c:
        rows["t0_random"].append({**c.row(), **score(c)})
    t0_best = max(rows["t0_random"], key=lambda r: r["sim2_mean"])
    chall = rows["challengers"][0]
    champ_file = load_champion()
    if champ_file and champ_file["scores"].get("embedder", champ_file.get("embedder")) == emb2.name:
        champ, champ_src = champ_file["scores"], "champion.json"
    else:
        champ, champ_src = t0_best, "t0_best_of_10_random (provisional: no champion.json for this embedder)"
    keep = ("sim2_clips", "sim2_mean", "tts_wer", "first_audio_p90_ms")
    proto = G.load_protocol()
    res = G.decide("tts", {k: champ.get(k) for k in keep}, {k: chall.get(k) for k in keep}, load_aa(), protocol=proto)
    boot = scorer.paired_bootstrap(champ.get("sim2_clips", {}), chall["sim2_clips"], proto["bootstrap"])
    decision = "reject" if smoke else res["decision"]
    out = {"date": today, "model": "tts", "decision": decision, "gate_decision": res["decision"], "failing": res["failing"],
           "smoke": smoke, "promotion": "off", "scorer": emb2.name, "selector": sel.name, "synth": syn.name,
           "champion_source": champ_src, "challenger_id": chall["id"], "t0_best_id": t0_best["id"],
           "sim2_delta_vs_champion": boot, "numbers": res["numbers"], "cutter": st, "candidates": rows,
           "n_texts": len(texts), "protocol_sha256": res["protocol_sha256"]}
    return out


def write_decision(out: dict, path: Path | None = None) -> Path:
    p = Path(path) if path else DECISIONS / f"{out['date']}-tts.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, indent=1, default=float))
    os.replace(tmp, p)
    return p


def print_numbers(out: dict) -> None:
    for grp in ("challengers", "t0_random"):
        for r in out["candidates"][grp]:
            print(f"{grp} {r['id']} dur={r['dur']} snr={r['snr_db']} sel={r.get('selector_score')} sim2_mean={r['sim2_mean']} "
                  f"wer={r['tts_wer']} p90_ms={r['first_audio_p90_ms']}")
    print(f"decision={out['decision']} gate={out['gate_decision']} failing={','.join(out['failing'])} smoke={out['smoke']}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--synth", default="pocket")
    ap.add_argument("--embedder", default="wavlm", help="second model: wavlm | xvector | mfcc (smoke)")
    ap.add_argument("--k", type=int, default=3)
    ap.add_argument("--n-texts", type=int, default=20)
    ap.add_argument("--date")
    ap.add_argument("--out")
    ap.add_argument("--smoke-ok", action="store_true")
    a = ap.parse_args(argv)
    out = run(a)
    p = write_decision(out, a.out)
    print_numbers(out)
    print(f"decision file: {p}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
