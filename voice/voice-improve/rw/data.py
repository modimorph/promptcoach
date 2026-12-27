from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from . import common as C

TARGET_KEYS = ("target", "target_27b", "teacher", "expected")
INPUT_KEYS = ("input", "src_text", "raw", "text_in", "src")


def read_jsonl_plain(p: Path) -> list[dict]:
    out = []
    if Path(p).exists():
        for ln in Path(p).read_text(encoding="utf-8").splitlines():
            if ln.strip():
                try:
                    out.append(json.loads(ln))
                except ValueError:
                    pass
    return out


def gate_guard(gate_path: Path, locked_ids_file: str | None = None) -> dict:
    d = json.loads(Path(gate_path).read_text(encoding="utf-8"))
    hashes, ids, sessions = set(), set(), set()
    for it in d["items"]:
        ids.add(it["id"])
        sessions.add(it.get("session"))
        for k in ("src", "raw", "prev", "old_out"):
            if it.get(k):
                hashes.add(C.text_hash(it[k]))
    locked = set()
    lf = locked_ids_file or os.environ.get("VI_LOCKED_IDS")
    if lf and Path(lf).exists():
        locked = {x.strip() for x in Path(lf).read_text().split() if x.strip()}
    return {"hashes": hashes, "ids": ids, "sessions": sessions - {None}, "locked_ids": locked}


def _first(r: dict, keys):
    for k in keys:
        v = r.get(k)
        if isinstance(v, str) and v.strip():
            return v
    return None


def voice_rows(joined: list[dict]) -> list[dict]:
    out = []
    for j in joined:
        if j.get("src") == "replay":
            continue
        rw = j.get("rw") or {}
        tgt = _first(rw, TARGET_KEYS) or _first(j, TARGET_KEYS)
        inp = _first(rw, INPUT_KEYS) or _first(j, INPUT_KEYS)
        if tgt and inp:
            out.append({"input": inp, "target": tgt, "utt": j.get("utt"), "session": j.get("session") or (j.get("tel") or {}).get("session")})
    return out


def read_voice_joined(capture_root: Path, box=None) -> list[dict]:
    root = Path(capture_root)
    files = sorted((root / "utt").glob("*.jsonl.vi")) if (root / "utt").exists() else []
    if not files:
        return []
    if box is None:
        try:
            C.add_paths()
            from vi_crypto import Box
            box = Box()
        except Exception as e:  # noqa: BLE001
            return read_voice_joined_sys(root, why=type(e).__name__)
    rows = []
    for f in files:
        try:
            rows += box.read_jsonl(f)
        except Exception:
            continue
    return rows


SYS_PY = "/usr/bin/python3"


def read_voice_joined_sys(root: Path, why: str = "", py: str = SYS_PY, run=None) -> list[dict]:
    import subprocess
    if not Path(py).exists():
        print(f"voice rows: none ({why}; no {py})")
        return []
    try:
        r = (run or subprocess.run)([py, str(Path(__file__).resolve().parent / "voice_read.py"), str(root)],
                                    capture_output=True, text=True, timeout=300)
    except Exception as e:  # noqa: BLE001
        print(f"voice rows: none ({why}; system python {type(e).__name__})")
        return []
    rows = []
    for ln in (r.stdout or "").splitlines():
        try:
            rows.append(json.loads(ln))
        except ValueError:
            continue
    print(f"voice rows: {len(rows)} joined rows via system python ({why} in this venv; rc={r.returncode})")
    return rows


def coach_rows(coach_cfg: dict | None = None, data_dir: Path | None = None) -> list[dict]:
    C.add_paths()
    from coachlab import config as CC, datasets as DS
    from coachlab.harvest import read_jsonl
    cfg = coach_cfg or CC.load(os.environ.get("COACH_CONFIG") or str(C.COACH_CFG))
    d = Path(data_dir) if data_dir else CC.P(cfg["paths"]["data_dir"])
    prompts = read_jsonl(d / "clean" / "prompts.jsonl")
    events = read_jsonl(d / "clean" / "events.jsonl")
    teacher = {r["pid"]: r for r in read_jsonl(d / "teacher" / "cache.jsonl") if r.get("teacher_version") == DS._tv(cfg)}
    frac = cfg["split"]["dev_fraction"]
    train_p = [p for p in prompts if not DS.is_dev(p["pid"], frac)]
    from coachlab import prompts as PR
    events = PR.split_by_prompt(events).get(PR.base_version(), [])
    rows = DS.sft_rows(train_p, teacher, events, DS.rewrite_system(), cfg["teacher"]["keep_identity_share"])
    return rows


def row_input(r: dict) -> str:
    for m in reversed(r["prompt"]):
        if m["role"] == "user":
            return m["content"]
    return ""


def build(coach: list[dict], voice: list[dict], guard: dict, system: str, limit: int | None = None) -> tuple[list[dict], dict]:
    rows, dropped = [], {"gate": 0, "locked": 0}
    for src, items in (("coach", coach), ("voice", voice)):
        for r in items:
            if src == "coach":
                inp, tgt = row_input(r), r["completion"][0]["content"]
                row = dict(r)
            else:
                inp, tgt = r["input"], r["target"]
                row = {"prompt": [{"role": "system", "content": system}, {"role": "user", "content": inp}],
                       "completion": [{"role": "assistant", "content": tgt}], "utt": r.get("utt")}
                if r.get("session") in guard["sessions"]:
                    dropped["gate"] += 1
                    continue
            if C.text_hash(inp) in guard["hashes"]:
                dropped["gate"] += 1
                continue
            if row.get("utt") in guard["locked_ids"] or row.get("id") in guard["locked_ids"]:
                dropped["locked"] += 1
                continue
            row["src"] = src
            rows.append(row)
    if limit:
        rows = rows[:limit]
    h = hashlib.sha256()
    for r in rows:
        h.update(json.dumps([r["src"], r["prompt"], r["completion"]], sort_keys=True, ensure_ascii=False).encode())
    info = {"coach": sum(r["src"] == "coach" for r in rows), "voice": sum(r["src"] == "voice" for r in rows), "synthetic": 0,
            "total": len(rows), "dropped_gate": dropped["gate"], "dropped_locked": dropped["locked"], "data_hash": h.hexdigest()[:16]}
    return rows, info


def run(steps: C.Steps, gate_path: Path, capture_root: Path, smoke: bool = False, coach=None, voice=None, system: str | None = None,
        locked_ids_file: str | None = None) -> dict:
    if system is None:
        C.add_paths()
        from coachlab import datasets as DS
        system = DS.rewrite_system()
    guard = gate_guard(gate_path, locked_ids_file)
    coach = coach_rows() if coach is None else coach
    voice = voice_rows(read_voice_joined(capture_root)) if voice is None else voice
    rows, info = build(coach, voice, guard, system, 32 if smoke else None)
    steps.dir.mkdir(parents=True, exist_ok=True)
    with open(steps.dir / "train_rows.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    info["rows_file"] = "train_rows.jsonl"
    print(f"data: coach={info['coach']} voice={info['voice']} synthetic=0 dropped_gate={info['dropped_gate']} hash={info['data_hash']}")
    return info
