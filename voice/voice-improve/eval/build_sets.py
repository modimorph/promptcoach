#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
import tarfile
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVAL = ROOT / "eval"
SETS = EVAL / "sets"
LOCKED = EVAL / "locked"
DATA = ROOT / "data"
HOME = Path.home()
RW_SRC = HOME / "cluster/voice-live/stream/rw_evalset.jsonl"
SESSIONS = HOME / "cluster/voice-live/sessions"
COACH_AUDIO = HOME / "cluster/prompt-coach/data/audio"
RW_SESSION_LT = 0.34
SIRI = {"17-46-04", "17-46-44", "18-45-25", "19-03-11", "19-04-05"}
REF_USED = ["014401DE-CEED-4C46-AFDD-70D179FF2267", "38D6277E-1A4F-4BA9-B37B-45C741AFB844",
            "756F8F85-2836-4DDF-A590-C33DD3D6BAD8", "FC9472A8-1335-459E-8855-D7F1E210A291"]
POOL_SKIP = REF_USED + ["u-5e9d3866-51fb-47a8-b9a1-6459e97afa89", "u-6e7db564-cced-43c5-8a55-4ddd90b67b6e",
                        "405D41D4-434D-45CB-AA44-0827F0714CD6"]
GOLDEN_LOCK_PC = "C:/cluster/prompt-coach/data/golden/golden.lock"
GRADER_VERSION = "v2.0"


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def canon(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=1) + "\n"


def item_sha(obj) -> str:
    return sha256_bytes(json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode())


def hash_bucket(item_id: str, salt: str) -> float:
    return int(hashlib.sha256(f"{salt}:{item_id}".encode()).hexdigest()[:8], 16) / 2 ** 32


def load_salt(protocol: Path | None = None) -> tuple[str, str]:
    protocol = protocol or EVAL / "protocol.toml"
    if protocol.exists():
        txt = protocol.read_text(encoding="utf-8")
        try:
            import tomllib
            return tomllib.loads(txt)["sets"]["salt"], "protocol.toml"
        except Exception:
            sec = re.search(r"^\[sets\]\s*$(.*?)(?=^\[)", txt, re.S | re.M)
            m = re.search(r'^salt\s*=\s*"([^"]+)"', sec.group(1) if sec else "", re.M)
            if m:
                return m.group(1), "protocol.toml"
    return "STUB-SALT-V2-DO-NOT-FREEZE", "stub"


def split_lowest(ids: list[str], salt: str, n_locked: int) -> tuple[list[str], list[str]]:
    order = sorted(ids, key=lambda i: (hash_bucket(i, salt), i))
    return sorted(order[:n_locked]), sorted(order[n_locked:])


def split_by_session(items: list[dict], salt: str, max_locked: int) -> tuple[list[str], list[str]]:
    sizes: dict[str, int] = {}
    for x in items:
        sizes[x["session"]] = sizes.get(x["session"], 0) + 1
    locked_s, n = set(), 0
    for s in sorted(sizes, key=lambda s: (hash_bucket(s, salt), s)):
        if n + sizes[s] > max_locked:
            break
        locked_s.add(s)
        n += sizes[s]
    return (sorted(x["id"] for x in items if x["session"] in locked_s),
            sorted(x["id"] for x in items if x["session"] not in locked_s))


def split_by_session_bucket(items: list[dict], salt: str, lt: float) -> tuple[list[str], list[str]]:
    locked_s = {x["session"] for x in items if hash_bucket(x["session"], salt) < lt}
    return (sorted(x["id"] for x in items if x["session"] in locked_s),
            sorted(x["id"] for x in items if x["session"] not in locked_s))


def split_below(ids: list[str], salt: str, lt: float) -> tuple[list[str], list[str]]:
    locked = sorted(i for i in ids if hash_bucket(i, salt) < lt)
    gate = sorted(i for i in ids if hash_bucket(i, salt) >= lt)
    return locked, gate


def leak_audit(items: list[dict], locked_ids: set[str]) -> dict:
    by_id = {x["id"]: x for x in items}
    chunks = [x for x in items if x["kind"] == "chunk"]
    sents = [x for x in items if x["kind"] == "sentence"]
    n = 0
    for s in sents:
        for c in chunks:
            if c["session"] == s["session"] and c["raw"] and c["raw"] in s["raw"] and ((s["id"] in locked_ids) != (c["id"] in locked_ids)):
                n += 1
                break
    return {"sentence_items": len(sents), "sentences_straddling_split": n, "items": len(by_id)}


def pick_clips(cands: list[dict], salt: str, n: int, caps: dict | None = None) -> list[dict]:
    caps = caps or {}
    out, per = [], {}
    for c in sorted(cands, key=lambda c: (hash_bucket(c["id"], salt), c["id"])):
        cap = caps.get(c["src"], 3)
        if per.get(c["src"], 0) >= cap:
            continue
        per[c["src"]] = per.get(c["src"], 0) + 1
        out.append(c)
        if len(out) == n:
            break
    return out


def segment_speech(rms_db: list[float], frame_s: float, min_s: float, max_s: float, min_pause_s: float = 0.3) -> list[tuple[float, float]]:
    if not rms_db:
        return []
    thr = sorted(rms_db)[int(0.35 * len(rms_db))] + 6.0
    sp = [v > thr for v in rms_db]
    pauses, i, n = [], 0, len(sp)
    while i < n:
        if not sp[i]:
            j = i
            while j < n and not sp[j]:
                j += 1
            if (j - i) * frame_s >= min_pause_s and i > 0 and j < n:
                pauses.append((i + j) / 2 * frame_s)
            i = j
        else:
            i += 1
    total = n * frame_s
    segs, start = [], 0.0
    cuts = pauses + [total]
    for c in cuts:
        if c - start > max_s:
            start = c
            continue
        if c - start >= min_s:
            segs.append((round(start, 2), round(c, 2)))
            start = c
    return segs


def decode_wav24(src: Path) -> tuple[list[int], int]:
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-ar", "24000", "-ac", "1", "-f", "s16le", "-"],
                         check=True, capture_output=True).stdout
    return np.frombuffer(raw, dtype="<i2"), 24000


def rms_frames(x, sr: int, frame_s: float = 0.02) -> list[float]:
    import numpy as np
    f = int(sr * frame_s)
    k = len(x) // f
    a = x[: k * f].astype("float32").reshape(k, f) / 32768.0
    return list(20 * np.log10(np.sqrt((a ** 2).mean(1)) + 1e-9))


def to_flac(src: Path, dst: Path, start: float | None = None, dur: float | None = None) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-v", "error", "-y"]
    if start is not None:
        cmd += ["-ss", f"{start:.2f}", "-t", f"{dur:.2f}"]
    cmd += ["-i", str(src), "-ar", "24000", "-ac", "1", "-c:a", "flac", "-map_metadata", "-1", "-bitexact", str(dst)]
    subprocess.run(cmd, check=True)
    os.chmod(dst, 0o600)


def build_rw(salt: str) -> dict:
    items = [json.loads(l) for l in RW_SRC.read_text(encoding="utf-8").splitlines() if l.strip()]
    ids = [x["id"] for x in items]
    assert len(set(ids)) == len(ids)
    locked_ids, gate_ids = split_by_session_bucket(items, salt, RW_SESSION_LT)
    keep = ("id", "kind", "session", "raw", "src", "prev", "screenshot", "old_out")
    slim = {x["id"]: {k: x[k] for k in keep} for x in items}
    return {"all": items, "locked_ids": locked_ids, "gate_ids": gate_ids, "slim": slim,
            "audit": leak_audit(items, set(locked_ids))}


def build_asr_noreg(salt: str) -> dict:
    meta = DATA / "public_meta"
    vox = [json.loads(l) for l in (meta / "voxpopuli_cleaned_aa_v1.jsonl").read_text().splitlines() if l.strip()]
    vox = [v for v in vox if v["duration"] <= 20.0]
    vox.sort(key=lambda v: (hash_bucket(v["id"], salt), v["id"]))
    vox = vox[:60]
    vox_items = [{"id": v["id"], "block": v["id"].split("_")[0], "audio": "voxpopuli-cleaned-aa/" + v["url"],
                  "ref": v["transcript"], "dur": v["duration"]} for v in sorted(vox, key=lambda v: v["id"])]
    ear = [json.loads(l) for l in (meta / "earnings22_cleaned_aa_v1.jsonl").read_text().splitlines() if l.strip()]
    ear.sort(key=lambda e: (e["duration"], e["id"]))
    ear = ear[:2]
    ear_items = [{"id": e["id"], "block": e["id"], "audio": "earnings22-cleaned-aa/" + e["url"], "ref": e["transcript"],
                  "dur": e["duration"], "window_s": 30} for e in sorted(ear, key=lambda e: e["id"])]
    rows = list(csv.DictReader(open(meta / "metadata.csv", encoding="utf-8")))
    probe = [{"id": r["file_name"].split("/")[-1][:-4], "block": r["file_name"].split("/")[-1][:-4],
              "audio": "streaming-dictation-asr/data/" + r["file_name"], "ref": r["script"], "dur": float(r["duration_s"])}
             for r in rows if r["set"] == "en-dictation" and r["condition"] == "quiet" and float(r["duration_s"]) <= 40]
    probe.sort(key=lambda r: r["id"])
    return {"voxpopuli": vox_items, "earnings22": ear_items, "probe": probe}


def session_flacs() -> list[dict]:
    out = []
    for d in sorted(SESSIONS.glob("2026-*")):
        sid = d.name
        mic = d / "mic.wav"
        if mic.exists():
            out.append({"id": "s-" + sid[-8:], "dir": sid, "siri": sid[-8:] in SIRI, "src": str(mic)})
    return out


def pool_clips() -> list[dict]:
    cands = []
    skip = set(POOL_SKIP)
    for p in sorted(COACH_AUDIO.glob("*/*.opus")):
        if p.stem in skip:
            continue
        x, sr = decode_wav24(p)
        if len(x) / sr < 5.0:
            continue
        for (a, b) in segment_speech(rms_frames(x, sr), 0.02, 5.0, 10.0):
            seg = x[int(a * sr): int(b * sr)]
            if abs(seg).max() / 32768.0 >= 0.95:
                continue
            cands.append({"id": f"c-{p.stem[-8:].lower()}-{int(a * 100):05d}", "src": p.stem, "src_day": p.parent.name,
                          "start": a, "dur": round(b - a, 2), "path": str(p)})
    return cands


def write_json(p: Path, obj, mode: int | None = None) -> str:
    p.parent.mkdir(parents=True, exist_ok=True)
    txt = canon(obj)
    p.write_text(txt, encoding="utf-8")
    if mode:
        os.chmod(p, mode)
    return sha256_bytes(txt.encode())


def cmd_build(a) -> int:
    salt, salt_src = load_salt()
    print(f"salt source: {salt_src}; salt id {sha256_bytes(salt.encode())[:12]}")
    if salt_src == "stub":
        print("WARNING: stub salt. Re-run build after protocol.toml has [sets] salt, then freeze.")
    sys.path.insert(0, str(SETS))
    from tts_texts import GATE_TEXTS, LOCKED_TEXTS
    hashes: dict[str, str] = {}

    rw = build_rw(salt)
    hashes["rw_gate.json"] = write_json(SETS / "rw_gate.json", {
        "name": "rw_gate", "grader": GRADER_VERSION, "n": len(rw["gate_ids"]), "salt_id": sha256_bytes(salt.encode())[:12],
        "block_key": "session", "items": [rw["slim"][i] for i in rw["gate_ids"]]}, 0o600)

    nr = build_asr_noreg(salt)
    for key, fname in (("voxpopuli", "asr_noreg_voxpopuli.json"), ("earnings22", "asr_noreg_earnings22.json"),
                       ("probe", "asr_probe_dictation.json")):
        hashes[fname] = write_json(SETS / fname, {
            "name": fname[:-5], "grader": GRADER_VERSION, "n": len(nr[key]),
            "audio_root": "C:/models/asr/eval (WSL /mnt/c/models/asr/eval)", "items": nr[key],
            "note": {"voxpopuli": "60 lowest-bucket items of at most 20 s; block = recording session",
                     "earnings22": "the 2 shortest calls; audio cut into 30 s windows, texts joined; one block per call",
                     "probe": "public en-dictation quiet clips: a dictation-like probe, NOT the user's gold; veto key unused"}[key]})

    lock_txt = None
    try:
        lock_txt = subprocess.run(["ssh", "-o", "ConnectTimeout=8", "pc", f'powershell -NoProfile -Command "Get-Content {GOLDEN_LOCK_PC} -Raw"'],
                                  capture_output=True, text=True, timeout=30).stdout
        lock = json.loads(lock_txt)
    except Exception:
        lock = None
    hashes["nr_coach_golden.json"] = write_json(SETS / "nr_coach_golden.json", {
        "name": "nr_coach_golden", "grader": GRADER_VERSION, "n": 128,
        "pc_path": "C:/cluster/prompt-coach/data/golden/golden.jsonl",
        "file_sha256": (lock or {}).get("sha256", "unknown: PC unreachable at build time"),
        "note": "coach's own frozen golden set (coach gate, unchanged). Pointer only; content stays in coach's folder."})
    hashes["asr_gate_dictation.json"] = write_json(SETS / "asr_gate_dictation.json", {
        "name": "asr_gate_dictation", "grader": GRADER_VERSION, "n": 0, "items": [],
        "status": "EMPTY today: data/asr/gold.jsonl does not exist (the user has verified no dictation clip yet)",
        "rule": "gold items (status verified/corrected) with bucket >= 0.30 form the gate; bucket < 0.30 is L-ASR (locked)",
        "bucket": "eval.stats.hash_bucket(key, salt)", "source": "asrlab.store.gold(prompt-coach root)"})

    clip_dir = DATA / "day0" / "clips"
    cands = pool_clips() if not a.no_audio else []
    sources = sorted({c["src"] for c in cands})
    lens = {}
    for c in cands:
        lens[c["src"]] = lens.get(c["src"], 0) + c["dur"]
    caps = {s: (1 if lens[s] < 30 else 3) for s in sources}
    chosen = pick_clips(cands, salt, 16, caps)
    locked_clips = sorted(chosen[:6], key=lambda c: c["id"])
    gate_clips = sorted(chosen[6:16], key=lambda c: c["id"])
    for c in chosen:
        dst = clip_dir / f"{c['id']}.flac"
        if not dst.exists():
            to_flac(Path(c["path"]), dst, c["start"], c["dur"])
        c["sha256"] = sha256_file(dst)
        c["bytes"] = dst.stat().st_size
    strip = lambda c: {k: c[k] for k in ("id", "src", "src_day", "start", "dur", "sha256", "bytes")}
    hashes["tts_gate.json"] = write_json(SETS / "tts_gate.json", {
        "name": "tts_gate", "grader": GRADER_VERSION, "texts": [{"id": f"tg{i + 1:02d}", "text": t} for i, t in enumerate(GATE_TEXTS)],
        "clips": [strip(c) for c in gate_clips], "n_texts": 20, "n_clips": len(gate_clips),
        "clip_audio_pc": "~/vi/capture/keep/day0/gate/<id>.flac (WSL, mode 700)",
        "never_refs": "clips and their whole source clips must never be used as references"}, 0o600)

    cdir = LOCKED / "content"
    cdir.mkdir(parents=True, exist_ok=True)
    os.chmod(cdir, 0o700)
    l_rw = [{k: rw["slim"][i][k] for k in ("id", "kind", "session", "raw", "src", "prev")} for i in rw["locked_ids"]]
    (cdir / "l_rw.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n" for x in l_rw), encoding="utf-8")
    os.chmod(cdir / "l_rw.jsonl", 0o600)
    l_tts_texts = [{"id": f"tl{i + 1:02d}", "text": t} for i, t in enumerate(LOCKED_TEXTS)]
    (cdir / "l_tts_texts.jsonl").write_text("".join(json.dumps(x, sort_keys=True) + "\n" for x in l_tts_texts), encoding="utf-8")
    os.chmod(cdir / "l_tts_texts.jsonl", 0o600)
    manifest = {
        "version": GRADER_VERSION, "salt_id": sha256_bytes(salt.encode())[:12], "salt_source": salt_src,
        "note": "ids and sha256 only. Content: eval/locked/content (text) and PC ~/vi/capture/keep/day0/locked (audio). "
                "Only eval/final.py opens them, once, on 2026-11-30.",
        "sets": {
            "l_rw": {"n": len(l_rw), "rule": "session-level: sessions with bucket(session) < 0.34 are locked wholly, of the 175 rw_evalset items", "ids": rw["locked_ids"],
                     "item_sha256": {x["id"]: item_sha(x) for x in l_rw},
                     "late_part": "voice-live utterances of 2026-11-27 and 2026-11-28 with bucket < 0.30 (rule, no data yet)"},
            "l_asr": {"n": 0, "rule": "dictation gold items with bucket < 0.30", "ids": [], "gold_present_at_build": False,
                      "late_part": "voice-live utterances of 2026-11-27 and 2026-11-28 with bucket < 0.30, verified by the user on 2026-11-29"},
            "l_tts_texts": {"n": 20, "ids": [x["id"] for x in l_tts_texts], "item_sha256": {x["id"]: item_sha(x) for x in l_tts_texts}},
            "l_tts_clips": {"n": len(locked_clips), "min_seconds": 5.0, "ids": [c["id"] for c in locked_clips],
                            "item_sha256": {c["id"]: c["sha256"] for c in locked_clips},
                            "meta": {c["id"]: {"src": c["src"], "start": c["start"], "dur": c["dur"]} for c in locked_clips}},
        },
        "refs_never_from": sorted({c["src"] for c in chosen}),
    }
    for s in manifest["sets"].values():
        s["set_sha256"] = item_sha({k: v for k, v in s.items() if k in ("ids", "item_sha256")})
    msha = write_json(LOCKED / "MANIFEST.json", manifest, 0o644)
    (LOCKED / "MANIFEST.sha256").write_text(msha + "\n")
    g = {p.name: sha256_file(p) for p in sorted((SETS / "grader").glob("*")) if p.is_file()}
    hashes["grader.sha256.json"] = write_json(SETS / "grader.sha256.json", g)
    index = {n: h for n, h in sorted(hashes.items())}
    write_json(SETS / "SETS.json", {"grader": GRADER_VERSION, "files": index})
    (SETS / "SETS.sha256").write_text(sha256_file(SETS / "SETS.json") + "\n")
    print(f"rw: locked {len(l_rw)}, gate {len(rw['gate_ids'])}; leak audit {rw['audit']}")
    print(f"asr noreg: voxpopuli {len(nr['voxpopuli'])}, earnings22 {len(nr['earnings22'])}, probe {len(nr['probe'])}; dictation gold n=0")
    print(f"tts: texts gate 20, locked 20; clips pool {len(cands)} from {len(sources)} sources; gate {len(gate_clips)}, locked {len(locked_clips)}")
    print("MANIFEST sha256:", msha)
    print("SETS sha256:", (SETS / "SETS.sha256").read_text().strip())
    return 0


def cmd_verify(_a) -> int:
    ok = True
    msha = sha256_file(LOCKED / "MANIFEST.json")
    want = (LOCKED / "MANIFEST.sha256").read_text().strip()
    print("MANIFEST", "ok" if msha == want else "MISMATCH", msha)
    ok &= msha == want
    ssha = sha256_file(SETS / "SETS.json")
    swant = (SETS / "SETS.sha256").read_text().strip()
    print("SETS", "ok" if ssha == swant else "MISMATCH", ssha)
    ok &= ssha == swant
    idx = json.loads((SETS / "SETS.json").read_text())["files"]
    for n, h in idx.items():
        got = sha256_file(SETS / n)
        if got != h:
            print("MISMATCH", n)
            ok = False
    man = json.loads((LOCKED / "MANIFEST.json").read_text())
    for sid in ("l_rw", "l_tts_texts"):
        rows = [json.loads(l) for l in (LOCKED / "content" / f"{sid}.jsonl").read_text().splitlines()]
        bad = [r["id"] for r in rows if item_sha(r) != man["sets"][sid]["item_sha256"].get(r["id"])]
        print(sid, "ok" if not bad and len(rows) == man["sets"][sid]["n"] else f"MISMATCH {len(bad)}")
        ok &= not bad
    return 0 if ok else 1


def cmd_push_audio(a) -> int:
    stage = DATA / "day0"
    sess_dir = stage / "sessions"
    meta = []
    total = 0
    for s in session_flacs():
        dst = sess_dir / f"{s['id']}.flac"
        if not dst.exists():
            to_flac(Path(s["src"]), dst)
        meta.append({"id": s["id"], "siri_selftest": s["siri"], "bytes": dst.stat().st_size, "sha256": sha256_file(dst)})
        total += dst.stat().st_size
    clips_sets = json.loads((LOCKED / "MANIFEST.json").read_text())["sets"]["l_tts_clips"]["ids"]
    gate_clips = [c["id"] for c in json.loads((SETS / "tts_gate.json").read_text())["clips"]]
    for kind, ids in (("locked", clips_sets), ("gate", gate_clips)):
        for cid in ids:
            total += (stage / "clips" / f"{cid}.flac").stat().st_size
    if total > 30 * 1_000_000:
        print(f"STOP: {total} bytes of FLAC is over the 30 MB budget")
        return 2
    tar = DATA / "day0.tar"
    with tarfile.open(tar, "w") as t:
        for m in meta:
            t.add(sess_dir / f"{m['id']}.flac", arcname=f"sessions/{m['id']}.flac")
        for cid in clips_sets:
            t.add(stage / "clips" / f"{cid}.flac", arcname=f"locked/{cid}.flac")
        for cid in gate_clips:
            t.add(stage / "clips" / f"{cid}.flac", arcname=f"gate/{cid}.flac")
    sent = tar.stat().st_size
    write_json(SETS / "day0_audio.json", {"n_sessions": len(meta), "sessions": meta, "locked_clips": clips_sets,
                                          "gate_clips": gate_clips, "flac_bytes_total": total,
                                          "note": "audio itself is not in the repo; WSL ~/vi/capture/keep/day0/{sessions,locked,gate}"})
    if a.dry:
        print(f"dry: tar {sent} bytes, flac total {total}")
        return 0
    scratch = HOME / "cluster/voice-improve/state/v2"
    subprocess.run(["scp", "-q", str(tar), "pc:C:/cluster/_day0.tar"], check=True)
    sh = ("set -e; D=$HOME/vi/capture/keep/day0; mkdir -p $HOME/vi/capture/keep; chmod 700 $HOME/vi $HOME/vi/capture $HOME/vi/capture/keep; "
          "mkdir -p $D; chmod 700 $D; tar -xf /mnt/c/cluster/_day0.tar -C $D; chmod -R go-rwx $D; rm -f /mnt/c/cluster/_day0.tar; "
          "find $D -type f | wc -l; stat -c '%a' $D")
    (scratch / "unpack.sh").write_text(sh)
    subprocess.run(["scp", "-q", str(scratch / "unpack.sh"), "pc:C:/cluster/_vi_unpack.sh"], check=True)
    ps = (scratch / "unpack.ps1")
    ps.write_text('& "C:\\Program Files\\WSL\\wsl.exe" -d Ubuntu-24.04 -- bash /mnt/c/cluster/_vi_unpack.sh\n')
    subprocess.run(["scp", "-q", str(ps), "pc:C:/cluster/_vi_unpack.ps1"], check=True)
    r = subprocess.run(["ssh", "pc", "powershell -NoProfile -ExecutionPolicy Bypass -File C:\\cluster\\_vi_unpack.ps1"],
                       capture_output=True, text=True)
    print(r.stdout.strip(), r.stderr.strip()[:200])
    (SETS / "day0_audio.json").write_text(canon({**json.loads((SETS / "day0_audio.json").read_text()), "bytes_sent_scp": sent}))
    print(f"bytes sent (tar): {sent}")
    return r.returncode


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); b.add_argument("--no-audio", action="store_true"); b.set_defaults(fn=cmd_build)
    sub.add_parser("verify").set_defaults(fn=cmd_verify)
    p = sub.add_parser("push-audio"); p.add_argument("--dry", action="store_true"); p.set_defaults(fn=cmd_push_audio)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
