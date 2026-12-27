from __future__ import annotations

import contextlib
import json
import time
from pathlib import Path
from types import SimpleNamespace

from . import common as C

MAX_ROWS = 200
MAX_SECONDS = 8 * 60
EDIT_BAND = (0.0, 0.5)
CACHE = "teacher_voice_cache.jsonl"


def real_writer():
    C.add_paths()
    from coachlab import config as CC, pc_stages as PS, teacher as TE
    import os
    cfg = CC.load(os.environ.get("COACH_CONFIG") or str(C.COACH_CFG))
    t = cfg["teacher"]
    ctx = SimpleNamespace(cfg=cfg, log=lambda m: print(f"writer: {m}"))
    return (lambda: PS.Writer(ctx)), TE.http_ask(t["base_url"], t["model"])


def candidates(joined: list[dict], guard: dict, have_targets: set[str]) -> list[dict]:
    out, seen = [], set(have_targets)
    for j in joined:
        if j.get("src") == "replay":
            continue
        rw = j.get("rw") or {}
        inp = next((rw.get(k) or j.get(k) for k in ("input", "src_text", "raw", "text_in", "src")
                    if isinstance(rw.get(k) or j.get(k), str) and (rw.get(k) or j.get(k)).strip()), None)
        if not inp:
            continue
        if any(isinstance(rw.get(k) or j.get(k), str) and (rw.get(k) or j.get(k)).strip() for k in ("target", "target_27b", "teacher", "expected")):
            continue
        sess = j.get("session") or (j.get("tel") or {}).get("session")
        h = C.text_hash(inp)
        if h in seen or h in guard["hashes"] or sess in guard["sessions"] or j.get("utt") in guard["locked_ids"]:
            continue
        seen.add(h)
        out.append({"input": inp, "prev": rw.get("prev") or j.get("prev") or "", "utt": j.get("utt"), "session": sess, "hash": h})
    return out


def read_cache(p: Path) -> dict:
    d = {}
    if Path(p).exists():
        for ln in Path(p).read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(ln)
                d[r["hash"]] = r
            except (ValueError, KeyError):
                pass
    return d


def judge_target(item: dict, ask) -> tuple[str | None, str]:
    from eval import baseline as B
    r = B.rw_generate(item, call=lambda system, user, mt: (ask(system, user), 0.0, 0.0))
    if r.get("error"):
        return None, "error"
    if r["guard_fail"]:
        return None, "guard"
    if r["viol"]:
        return None, "fidelity"
    if r["edit"] is None or not (EDIT_BAND[0] <= r["edit"] <= EDIT_BAND[1]):
        return None, "edit"
    return r["out"], "ok"


def run(steps: C.Steps, cands: list[dict], ask, session, system: str, deadline_ts: float | None = None, max_rows: int = MAX_ROWS,
        max_seconds: float = MAX_SECONDS, clock=time.time, stop=None) -> dict:
    from eval import baseline as B  # noqa: F401  (fail early if the grader is missing)
    steps.dir.mkdir(parents=True, exist_ok=True)
    cache_p = steps.dir / CACHE
    cache = read_cache(cache_p)
    rows_p = steps.dir / "train_rows.jsonl"
    existing = set()
    if rows_p.exists():
        for ln in rows_p.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                r = json.loads(ln)
                if r.get("src") == "voice":
                    existing.add(C.text_hash(r["prompt"][-1]["content"]))
    st = {"status": "ok", "candidates": len(cands), "asked": 0, "cached": 0, "kept": 0, "already_in_rows": 0,
          "dropped": {"guard": 0, "fidelity": 0, "edit": 0, "error": 0}, "capped": False}
    todo = [c for c in cands if c["hash"] not in existing]
    st["already_in_rows"] = len(cands) - len(todo)
    new_rows = []

    def take(c, rec):
        if rec["ok"]:
            if st["kept"] >= max_rows:
                st["capped"] = True
                return
            st["kept"] += 1
            new_rows.append({"prompt": [{"role": "system", "content": system}, {"role": "user", "content": c["input"]}],
                             "completion": [{"role": "assistant", "content": rec["target"]}], "utt": c.get("utt"), "src": "voice"})
        else:
            st["dropped"][rec["reason"]] += 1

    need_writer = [c for c in todo if c["hash"] not in cache]
    ctx = session() if (session and need_writer) else contextlib.nullcontext()
    t0 = clock()
    with ctx, open(cache_p, "a", encoding="utf-8") as f:
        for c in todo:
            if st["kept"] >= max_rows:
                st["capped"] = True
                break
            if c["hash"] in cache:
                st["cached"] += 1
                take(c, cache[c["hash"]])
                continue
            if deadline_ts and clock() >= deadline_ts:
                st["status"] = "SKIPPED: deadline"
                break
            if stop and stop():
                st["status"] = "SKIPPED: live"
                break
            if clock() - t0 >= max_seconds:
                st["capped"] = True
                break
            st["asked"] += 1
            try:
                tgt, why = judge_target({"src": c["input"], "prev": c["prev"]}, ask)
            except Exception:
                if stop and stop():
                    st["status"] = "SKIPPED: live"
                    break
                tgt, why = None, "error"
            if why == "error" and stop and stop():
                st["status"] = "SKIPPED: live"
                break
            rec = {"hash": c["hash"], "ok": tgt is not None, "target": tgt, "reason": why}
            if why != "error":
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f.flush()
            take(c, rec)
    if new_rows:
        with open(rows_p, "a", encoding="utf-8") as f:
            for r in new_rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"teacher_voice: candidates={st['candidates']} asked={st['asked']} cached={st['cached']} kept={st['kept']} "
          f"dropped={sum(st['dropped'].values())} status={st['status']}")
    return st
