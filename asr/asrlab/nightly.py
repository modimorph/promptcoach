import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from . import splitter, store, vocab as V
from .textnorm import norm_words

TRIGGER_N = 100
TRIGGER_MIN = 30.0


class Stop(Exception):
    pass


def deadline_check(hhmm: str | None):
    if not hhmm:
        return lambda: None
    h, m = map(int, hhmm.split(":"))
    end = dt.datetime.now().replace(hour=h, minute=m, second=0, microsecond=0)

    def check():
        if dt.datetime.now() >= end:
            raise Stop(f"deadline {hhmm}")
    return check


def report_path(r: Path, day: str) -> Path:
    return r / f"asr/reports/{day}.json"


def load_report(r: Path, day: str) -> dict:
    p = report_path(r, day)
    return json.loads(p.read_text()) if p.exists() else {"date": day, "status": "ok", "note": ""}


def save_report(r: Path, rep: dict) -> None:
    rep["generated_at"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    store.write_json(report_path(r, rep["date"]), rep)
    store.write_json(r / "asr/reports/latest.json", rep)


def pool(r: Path, days: int = 30) -> dict:
    cut = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    spans = store.read_jsonl(r / "data/asr/spans/latest.jsonl")
    hand = {x["span_id"]: x["label"] for x in store.read_jsonl(r / "data/asr/span-labels.jsonl")}
    acc = [s for s in spans if (s.get("ts") or "") >= cut and (hand.get(s["span_id"]) == "E" or
                                                                 (s["span_id"] not in hand and s.get("rule_a_label") == "asr_error"))]
    gold = store.gold(r)
    return {"accepted": len(acc), "keys": len({s["key"] for s in acc}),
            "minutes": round(sum((g.get("dur_s") or 0) for g in gold.values()) / 60, 1), "labels": len(hand)}


def voter_for(r: Path, clips: list[Path]):
    py = Path.home() / "tts/bin/python"
    if not py.exists() or not clips:
        return None
    with tempfile.TemporaryDirectory() as td:
        i, o = Path(td) / "in.json", Path(td) / "out.json"
        i.write_text(json.dumps([str(c) for c in clips]))
        env = dict(os.environ, PYTHONPATH=str(r / "asr"), HF_HUB_OFFLINE="1")
        p = subprocess.run([str(py), "-m", "asrlab.vote", str(i), str(o)], env=env, capture_output=True, text=True, timeout=1800)
        if p.returncode != 0 or not o.exists():
            print(f"vote failed: {p.stderr[-400:]}")
            return None
        got = json.loads(o.read_text())
    return lambda ap: got.get(str(ap))


def run(r: Path, deadline: str | None, gpu: bool = True) -> int:
    check = deadline_check(deadline)
    day = dt.date.today().isoformat()
    rep = load_report(r, day)
    runs = r / f"asr/runs/{day}"; runs.mkdir(parents=True, exist_ok=True)
    try:
        prompts = store.read_jsonl(r / "data/clean/prompts.jsonl")
        cur = r / "asr/vocab/current.json"
        old = json.loads(cur.read_text()) if cur.exists() else None
        v = V.build(prompts, store.gold(r))
        d = V.diff_lists(old, v)
        store.write_json(r / f"asr/vocab/vocab-{dt.date.today():%Y%m%d}.json", v); store.write_json(cur, v)
        rep["vocab"] = {"size": len(v["terms"]), "added": d["added"], "removed": d["removed"]}
        check()
        utts = splitter.utterances(r)
        acoustic = voter = None
        from .hfasr import DEFAULT_PATH
        if gpu and utts and Path(DEFAULT_PATH).exists():
            voter = voter_for(r, [store.audio_path(r, c["audio_ref"]) for c in utts])
            check()
            try:
                from .hfasr import HFASR, acoustic_scorer
                acoustic = acoustic_scorer(HFASR(DEFAULT_PATH))
            except Exception as e:  # noqa: BLE001  (no torch, missing processor files, OOM): run without signal 3
                rep["note"] = f"acoustic off: {type(e).__name__}: {str(e)[:120]}"
        spans = splitter.run(r, acoustic=acoustic, voter=voter)
        out = r / "data/asr/spans"; out.mkdir(parents=True, exist_ok=True)
        txt = "".join(json.dumps(s, ensure_ascii=False) + "\n" for s in spans)
        (out / f"spans-{dt.date.today():%Y%m%d}.jsonl").write_text(txt); (out / "latest.jsonl").write_text(txt)
        check()
        p = pool(r)
        cal = None
        labels = {x["span_id"]: x["label"] for x in store.read_jsonl(r / "data/asr/span-labels.jsonl")}
        if labels:
            cal = splitter.calibrate(spans, labels)
        g = store.gold(r)
        rep["splitter"] = {"candidates": sum(1 for s in spans if s["align"] == "candidate"),
                           "accepted": sum(1 for s in spans if s.get("rule_a_label") == "asr_error"),
                           "cumulative_accepted": p["accepted"], "trigger_n": TRIGGER_N, "labels": p["labels"],
                           "precision": (cal or {}).get("rule_a", {}).get("precision"),
                           "signals": {"acoustic": acoustic is not None, "vote": voter is not None}}
        rep["gold"] = {"verified": len(g), "heldout": sum(1 for x in g.values() if x.get("heldout")),
                       "to_verify": None}
        sunday = dt.date.today().weekday() == 6
        if not sunday:
            rep["train"] = "skip: not Sunday"
        elif p["accepted"] < TRIGGER_N or p["minutes"] < TRIGGER_MIN:
            rep["train"] = f"skip: below minimum ({p['accepted']}/{TRIGGER_N} spans, {p['minutes']}/{TRIGGER_MIN} min)"
        else:
            rep["train"] = "due: weekly LoRA (W1) - not run in week 1 (no personal training before the gate exists)"
        rep["status"] = "ok"
        save_report(r, rep)
        print(json.dumps({k: rep.get(k) for k in ("vocab", "splitter", "gold", "train")}))
        return 0
    except Stop as e:
        rep["status"] = "skipped"; rep["note"] = f"stopped: {e}"
        save_report(r, rep); print(rep["note"]); return 4


def gate(r: Path, deadline: str | None) -> int:
    day = dt.date.today().isoformat()
    rep = load_report(r, day)
    sys.path.insert(0, str(r / "lab"))
    from coachlab.ledger import Ledger
    led = Ledger(r / "state/asr")
    ch = led.champion()
    last = next((e for e in reversed(led.entries()) if e.get("decision")), None)
    rep["champion"] = ch.get("id", "base")
    rep["last_gate"] = ({"date": (last.get("ts") or "")[:10], "decision": last["decision"], "failing": last.get("failing", [])}
                        if last else {"date": day, "decision": "none: no challenger", "failing": []})
    save_report(r, rep)
    print(f"gate: champion {rep['champion']}, {rep['last_gate']['decision']}")
    return 0


VOICE_MIN_REQUIRED = 15.0
VOICE_MIN_WORDS = 3
VOICE_MAX_S = 30.0
MIN_TRAIN_ROWS = 10
GPU_LOCK = "/mnt/c/cluster/tmp/gpu.lock"
NOREG_ROOT = Path("/mnt/c/models/asr/eval")


def vi_root(arg: str | None = None) -> Path:
    for c in (arg, os.environ.get("VI_ROOT"), Path.home() / "cluster/voice-improve", "/mnt/c/cluster/voice-improve"):
        if c and (Path(c).expanduser() / "eval/gate.py").exists():
            return Path(c).expanduser()
    return Path.home() / "cluster/voice-improve"


def select_voice(rows: list[dict]) -> list[dict]:
    out = []
    for x in rows:
        a = x.get("asr") or {}
        secs = float(a.get("audio_secs") or 0)
        if x.get("src") == "replay" or not x.get("utt"):
            continue
        if len(norm_words(a.get("text") or "")) < VOICE_MIN_WORDS or not 1.0 <= secs <= VOICE_MAX_S:
            continue
        out.append({"utt": x["utt"], "text": a["text"], "secs": secs, "day": x.get("day")})
    return out


def read_capture(capture_root: Path, since: str | None = None) -> list[dict]:
    try:
        sys.path.insert(0, str(vi_root() / "capture"))
        from vi_crypto import Box
        box = Box()
    except Exception:  # noqa: BLE001  (no cryptography, no key)
        return []
    rows = []
    for f in sorted((capture_root / "utt").glob("*.jsonl.vi")):
        day = f.name.split(".")[0]
        if since and day < since:
            continue
        for x in box.read_jsonl(f):
            rows.append({**x, "day": day})
    return rows


def voice_manifest(capture_root: Path, chosen: list[dict], out: Path) -> list[dict]:
    sys.path.insert(0, str(vi_root() / "capture"))
    from vi_crypto import Box
    box = Box()
    d = out / "voice"
    d.mkdir(parents=True, exist_ok=True)
    man = []
    for c in chosen:
        src = capture_root / "raw" / c["day"] / "asr" / f"{c['utt']}.flac.vi"
        if not src.exists():
            continue
        p = d / f"{c['utt']}.flac"
        p.write_bytes(box.read_file(src))
        os.chmod(p, 0o600)
        man.append({"key": f"voice-{c['utt']}", "audio": str(p), "text": c["text"], "secs": c["secs"]})
    return man


def dictation_rows(r: Path) -> list[dict]:
    out = []
    for k, g in store.gold(r).items():
        if g.get("status") == "unusable" or store.is_heldout(k):
            continue
        p = store.audio_path(r, g["audio_ref"])
        if p.exists():
            out.append({"key": k, "audio": str(p), "text": g["gold"], "secs": float(g.get("dur_s") or 0)})
    return out


def train_steps(n_rows: int) -> int:
    return min(300, max(10, -(-2 * n_rows // 4)))


SP_ARMS = ("S0", "S25", "S50", "S75", "P0", "P10", "P25")
ARM_IDS = ("A1", "A2", "A3") + SP_ARMS
DOSES = (25, 50, 100)
POOL_MANIFEST = os.environ.get("ASR_POOL_MANIFEST", "/mnt/c/models/asr/pool/manifest.jsonl")


def arm_spec(vi: Path, arm: str) -> dict:
    try:
        import tomllib as _toml
    except ImportError:
        import tomli as _toml
    if arm not in ARM_IDS:
        raise ValueError(f"arm {arm} is not an ASR arm of V7: {ARM_IDS}")
    arms = _toml.loads((vi / "queue/arms.toml").read_text())["arm"]
    spec = dict(arms[arm])
    spec.setdefault("target", "decoder")
    return spec


def dose_subset(rows: list[dict], pct: float, seed: int = 7) -> list[dict]:
    if not 0 < pct <= 100:
        raise ValueError(f"dose {pct} not in (0, 100]")
    order = sorted(rows, key=lambda x: hashlib.sha256(f"{seed}:{x['key']}".encode()).hexdigest())
    if pct >= 100:
        return order
    goal, tot, out = sum(x["secs"] for x in rows) * pct / 100, 0.0, []
    for x in order:
        if tot >= goal:
            break
        out.append(x)
        tot += x["secs"]
    return out


def pooled_control(pool: list[dict], minutes: float, seed: int = 7) -> list[dict]:
    have = [x for x in pool if float(x.get("secs") or 0) > 0]
    if sum(x["secs"] for x in have) / 60 < minutes:
        return []
    return dose_subset([{**x, "secs": float(x["secs"])} for x in have], 100 * minutes * 60 / sum(x["secs"] for x in have), seed)


def run_trainer(manifest: Path, steps: int, out: Path, targets: str = "decoder") -> dict:
    asr_dir = Path(__file__).resolve().parent.parent
    cmd = [sys.executable, "-m", "asrlab.train_lora", "--new", str(manifest), "--steps", str(steps), "--out", str(out)]
    if targets != "decoder":
        cmd += ["--targets", targets]
    p = subprocess.run(cmd, cwd=str(asr_dir), env=dict(os.environ, HF_HUB_OFFLINE="1", PYTHONPATH=str(asr_dir)),
                       capture_output=True, text=True)
    tj = out / "train.json"
    if not tj.exists():
        raise RuntimeError(f"train_lora failed rc={p.returncode}")
    t = json.loads(tj.read_text())
    return {k: t.get(k) for k in ("steps", "rows_new", "loss_first", "loss_last10", "keys_ok")}


def gate_items(vi: Path, r: Path) -> list[dict]:
    ds = json.loads((vi / "eval/sets/asr_gate_dictation.json").read_text())
    out = []
    for i in ds.get("items", []):
        k = i.get("id") or i.get("key")
        ref = i.get("ref") or i.get("gold")
        a = i.get("audio") or i.get("audio_ref")
        if k and ref and a:
            pa = Path(a) if Path(a).is_absolute() else store.audio_path(r, a)
            out.append({"id": k, "session": i.get("session") or str(k)[:10], "audio": str(pa), "ref": ref})
    return out


def pc_evaluate(vi: Path, r: Path, adapter: str | None, proto: dict, items: list[dict]) -> dict:
    import time
    import torch
    from . import audio as A
    from .hfasr import HFASR
    sys.path.insert(0, str(vi))
    from eval import stats as S
    asr = HFASR(adapter=adapter)

    def tx(wav):
        with torch.autocast("cuda", dtype=torch.bfloat16):
            return asr.transcribe(wav, language="English")
    sha, tot = proto["textnorm"]["sha256"], [0.0, 0.0]

    def hyps_for(paths):
        hs = []
        for p in paths:
            w = A.load(p)
            t0 = time.time()
            hs.append(tx(w))
            tot[0] += time.time() - t0
            tot[1] += len(w) / 16000
        return hs
    res: dict = {}
    cnt = S.wer_counts([i["ref"] for i in items], hyps_for([i["audio"] for i in items]), sha) if items else []
    res["utts"] = [{"id": i["id"], "session": i["session"], "edits": c[0], "n_ref": c[1]} for i, c in zip(items, cnt)]
    res["wer_dictation_gold"] = sum(c[0] for c in cnt) / (sum(c[1] for c in cnt) or 1) if cnt else float("nan")
    for name in ("earnings22", "voxpopuli"):
        ds = json.loads((vi / f"eval/sets/asr_noreg_{name}.json").read_text())
        its = [x for x in ds["items"] if (NOREG_ROOT / x["audio"]).exists()]
        c = S.wer_counts([x["ref"] for x in its], hyps_for([NOREG_ROOT / x["audio"] for x in its]), sha) if its else []
        res[f"wer_noreg_{name}"] = sum(x[0] for x in c) / (sum(x[1] for x in c) or 1) if c else float("nan")
    res["rtf"] = tot[0] / tot[1] if tot[1] else float("nan")
    del asr
    torch.cuda.empty_cache()
    return res


def write_decision(vi: Path, day: str, rec: dict, suffix: str = "") -> Path:
    p = vi / f"state/decisions/{day.replace('-', '')}-asr{suffix}.json"
    rec = {"date": day, "model": "asr", "promotion": "off", **rec}
    p.parent.mkdir(parents=True, exist_ok=True)
    store.write_json(p, rec)
    return p


def read_pool(path: str | Path = POOL_MANIFEST) -> list[dict]:
    p = Path(path)
    return store.read_jsonl(p) if p.exists() else []


def arm_rows(arm: str, real: list[dict], pool: list[dict], dose: float = 100, seed: int = 7) -> tuple[list[dict], dict]:
    secs = lambda xs: sum(float(x.get("secs") or 0) for x in xs)          # noqa: E731
    use = dose_subset([{**x, "secs": float(x.get("secs") or 0)} for x in real], dose, seed) if real else []
    mix = {"arm": arm, "dose_pct": dose, "real_min_available": round(secs(real) / 60, 2), "real_min_used": 0.0,
           "pool_min_used": 0.0, "synthetic_pct": 0, "replay_pct": 0}
    if arm == "A2":
        rows = pooled_control(pool, secs(use) / 60, seed) if use else []
        mix["pool_min_used"] = round(secs(rows) / 60, 2)
        return rows, mix
    mix["real_min_used"] = round(secs(use) / 60, 2)
    return use, mix


REPLAY_MANIFEST = os.environ.get("ASR_REPLAY_MANIFEST", "/mnt/c/models/asr/replay/manifest.jsonl")
REPLAY_SOURCES = ("earnings22", "voxpopuli")
SHARE_TOLERANCE = 0.9


class EvalContamination(ValueError):
    pass


def _secs(x: dict) -> float:
    return float(x.get("secs") or x.get("dur_s") or 0)


def _vi_import(vi: Path):
    if str(vi) not in sys.path:
        sys.path.insert(0, str(vi))


def sp_shares(vi: Path, arm: str) -> dict:
    if arm not in SP_ARMS:
        raise ValueError(f"{arm} is not an S/P arm: {SP_ARMS}")
    spec = arm_spec(vi, arm)
    rec = spec.get("recipe") or {}
    return {"synthetic_pct": float(rec.get("synthetic_pct", 0)), "replay_pct": float(rec.get("replay_pct", 0)),
            "same_steps_as": spec.get("same_steps_as"), "seeds": int(spec.get("seeds", 1)),
            "forgetting_veto": bool(spec.get("forgetting_veto", False)), "budget_min": spec.get("budget_min")}


def synth_pool(vi: Path, root: str | Path | None = None):
    _vi_import(vi)
    from synth.pool import Pool
    return Pool(root or os.environ.get("SYNTH_POOL_ROOT") or vi / "synth/data/pool", sets_dir=vi / "eval/sets")


def synthetic_rows(entries: list[dict], real: list[dict]) -> list[dict]:
    by_key: dict[str, str] = {}
    for x in real:
        k = str(x.get("key", ""))
        by_key[k] = x["text"]
        if k.startswith("voice-"):
            by_key[k[len("voice-"):]] = x["text"]
    out = []
    for e in entries:
        t = by_key.get(str(e.get("source_id")))
        audio = e.get("audio_path") or e.get("path")
        if t is None or not audio or not e.get("text_sha256") or _secs(e) <= 0:
            continue
        if hashlib.sha256(t.encode("utf-8")).hexdigest() != e["text_sha256"]:
            continue
        out.append({"key": e["id"], "audio": str(audio), "text": t, "secs": _secs(e), "synthetic": True,
                    "source_id": e["source_id"], "engine": e.get("engine")})
    return out


def synthetic_mix(real: list[dict], pct: float, pool, seed: int = 7) -> tuple[list[dict], dict]:
    real = [dict(x) for x in real]
    mixed = pool.mix(real, pct / 100.0, seed=seed, kind="asr", weight=_secs) if pct > 0 else list(real)
    extra = mixed[len(real):]
    syn = synthetic_rows(extra, real)
    rs, ss = sum(_secs(x) for x in real), sum(x["secs"] for x in syn)
    actual = 100 * ss / (rs + ss) if rs + ss else 0.0
    return real + syn, {"synthetic_pct": pct, "synthetic_pct_actual": round(actual, 2), "synthetic_rows": len(syn),
                        "synthetic_min_used": round(ss / 60, 2), "synthetic_dropped_unresolved": len(extra) - len(syn),
                        "synthetic_engines": sorted({str(x.get("engine")) for x in syn})}


def read_replay(path: str | Path = REPLAY_MANIFEST) -> list[dict]:
    p = Path(path)
    return store.read_jsonl(p) if p.exists() else []


def eval_refs(vi: Path) -> tuple[set[str], set[str], list[dict]]:
    _vi_import(vi)
    from synth.pool import eval_ids
    ids = eval_ids(vi / "eval/sets")
    audio, items = set(), []

    def walk(o):
        if isinstance(o, dict):
            if any(k in o for k in ("id", "audio")):
                items.append(o)
            for k, v in o.items():
                if k in ("audio", "audio_ref", "path", "audio_path") and isinstance(v, str):
                    audio.add(Path(v).name)
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    for p in sorted((vi / "eval/sets").glob("*.json")):
        try:
            walk(json.loads(p.read_text(encoding="utf-8")))
        except (ValueError, OSError):
            continue
    return ids, audio, items


def replay_mix(vi: Path, real: list[dict], pct: float, replay: list[dict], seed: int = 7) -> tuple[list[dict], dict]:
    real = [dict(x) for x in real]
    info = {"replay_pct": pct, "replay_pct_actual": 0.0, "replay_rows": 0, "replay_min_used": 0.0, "replay_refused_eval": 0,
            "replay_refused_split": 0}
    if pct <= 0:
        return real, info
    ids, audio, _ = eval_refs(vi)
    cand = []
    for x in replay:
        if x.get("split") != "train" or x.get("source") not in REPLAY_SOURCES or _secs(x) <= 0:
            info["replay_refused_split"] += 1
        elif str(x.get("key")) in ids or Path(str(x.get("audio", ""))).name in audio:
            info["replay_refused_eval"] += 1
        else:
            cand.append({**x, "secs": _secs(x), "replay": True})
    rs = sum(_secs(x) for x in real)
    want = rs * pct / (100 - pct)
    cand.sort(key=lambda x: hashlib.sha256(f"{seed}:{x['key']}".encode()).hexdigest())
    got, picked = 0.0, []
    for x in cand:
        if got >= want:
            break
        picked.append(x)
        got += x["secs"]
    info.update(replay_rows=len(picked), replay_min_used=round(got / 60, 2),
                replay_pct_actual=round(100 * got / (rs + got), 2) if rs + got else 0.0)
    return real + picked, info


def no_synthetic_in_eval(vi: Path, items: list[dict], train_rows: list[dict] = ()) -> dict:
    ids, _, set_items = eval_refs(vi)
    bad = [str(i.get("id")) for i in set_items if i.get("synthetic") is True or str(i.get("id", "")).startswith("syn-")]
    if bad:
        raise EvalContamination(f"{len(bad)} synthetic item(s) in eval/sets")
    syn = [x for x in train_rows if x.get("synthetic")]
    rep = [x for x in train_rows if x.get("replay")]
    hit = [x["key"] for x in syn if x["key"] in ids or str(x.get("source_id")) in ids] + [x["key"] for x in rep if x["key"] in ids]
    if hit:
        raise EvalContamination(f"{len(hit)} synthetic/replay training row(s) share an id with eval/sets")
    keys = {x["key"] for x in syn + rep}
    paths = {str(x.get("audio")) for x in syn + rep}
    bad = [str(i.get("id")) for i in items if i.get("synthetic") or str(i.get("id", "")).startswith("syn-")
           or i.get("id") in keys or str(i.get("audio")) in paths]
    if bad:
        raise EvalContamination(f"{len(bad)} scoring item(s) are synthetic or training rows")
    return {"eval_items_checked": len(items), "eval_set_items_checked": len(set_items), "synthetic_rows": len(syn),
            "replay_rows": len(rep), "ok": True}


def sp_rows(vi: Path, arm: str, real: list[dict], dose: float = 100, seed: int = 7, pool=None,
            replay: list[dict] | None = None) -> tuple[list[dict], dict]:
    sh = sp_shares(vi, arm)
    use, mix = arm_rows(arm, real, [], dose, seed)
    mix.update(synthetic_pct=sh["synthetic_pct"], replay_pct=sh["replay_pct"])
    rows = use
    if sh["synthetic_pct"] > 0:
        rows, info = synthetic_mix(use, sh["synthetic_pct"], pool if pool is not None else synth_pool(vi), seed)
        mix.update(info)
        if info["synthetic_pct_actual"] < SHARE_TOLERANCE * sh["synthetic_pct"]:
            mix["short"] = "synthetic pool short"
            return [], mix
    if sh["replay_pct"] > 0:
        rows, info = replay_mix(vi, rows, sh["replay_pct"], read_replay() if replay is None else replay, seed)
        mix.update(info)
        if info["replay_pct_actual"] < SHARE_TOLERANCE * sh["replay_pct"]:
            mix["short"] = "replay manifest short"
            return [], mix
    if sh["same_steps_as"]:
        ref, _ = sp_rows(vi, sh["same_steps_as"], real, dose, seed, pool, replay)
        mix["steps"] = train_steps(len(ref)) if ref else None
        mix["same_steps_as"] = sh["same_steps_as"]
        if not ref:
            mix["short"] = f"{sh['same_steps_as']} could not be built, so its step count is unknown"
            return [], mix
    return rows, mix


def forgetting_veto(champ: dict, chall: dict, aa: dict | None) -> list[str]:
    gaps = (aa or {}).get("gaps", aa or {}) if isinstance(aa, dict) else {}
    out = []
    for k in ("wer_noreg_earnings22", "wer_noreg_voxpopuli"):
        a, b, g = champ.get(k), chall.get(k), gaps.get(k)
        ok = all(isinstance(v, (int, float)) and v == v for v in (a, b, g)) and b - a <= g
        if not ok:
            out.append(f"veto:forgetting_{k}")
    return out


def dataset_sha(man: Path) -> str:
    return hashlib.sha256(man.read_bytes()).hexdigest()


def confirm_handoff(vi: Path, rec: dict, arm: str, day: str, sh: dict) -> dict:
    if sh["seeds"] < 2:
        return {"action": "none", "reason": "arm has one seed"}
    if str(vi / "queue") not in sys.path:
        sys.path.insert(0, str(vi / "queue"))
    import confirm as CF
    req = CF.schedule({**rec, "arm": arm}, arm=arm, night=day.replace("-", ""), model="asr",
                      minutes_needed=float(sh.get("budget_min") or 0), minutes_free_tonight=0.0)
    if req.get("action") in ("same_night", "next_slot"):
        req["path"] = str(CF.write_request(req, vi / "state"))
    return req


def voice_cycle(r: Path, vi: Path, capture_root: Path | None = None, *, trainer=None, evaluator=pc_evaluate,
                voice_source=None, champion=None, day: str | None = None, check=lambda: None,
                arm: str = "A1", dose: float = 100, pool_source=None, seed: int = 7, synth_pool_obj=None,
                replay_source=None) -> dict:
    day = day or dt.date.today().isoformat()
    spec = arm_spec(vi, arm) if arm != "A1" else {"target": "decoder"}
    if trainer is None:
        trainer = (lambda m, st, o: run_trainer(m, st, o, targets=spec["target"]))
    tag = "" if (arm, dose) == ("A1", 100) else f"-{arm}-d{int(dose)}"
    capture_root = capture_root or Path(os.environ.get("VI_CAPTURE_ROOT", Path.home() / "vi/capture"))
    runs = r / f"asr/runs/{day}-voice{tag}"
    runs.mkdir(parents=True, exist_ok=True)
    chosen = select_voice((voice_source or read_capture)(capture_root))
    voice_min = round(sum(c["secs"] for c in chosen) / 60, 2)
    use_voice = voice_min >= VOICE_MIN_REQUIRED
    base = {"voice_min": voice_min, "voice_used": use_voice, "voice_min_required": VOICE_MIN_REQUIRED}
    dict_rows = dictation_rows(r)
    voice_rows: list[dict] = []
    try:
        if use_voice:
            voice_rows = voice_manifest(capture_root, chosen, runs)
        rows = dict_rows + voice_rows
        base.update(rows_dictation=len(dict_rows), rows_voice=len(voice_rows))
        steps = None
        if arm in SP_ARMS:
            rows, mix = sp_rows(vi, arm, rows, dose, seed, synth_pool_obj,
                                replay_source() if replay_source else None)
            steps = mix.pop("steps", None)
            base.update(arm=arm, targets=spec["target"], data_mix=mix, seed=seed)
            if mix.get("short"):
                rec = {**base, "verdict": "no_candidate", "failing": [], "numbers": {}, "why": mix["short"]}
                return {**rec, "path": str(write_decision(vi, day, rec, tag))}
            base["eval_guard"] = no_synthetic_in_eval(vi, gate_items(vi, r), rows)
        elif (arm, dose) != ("A1", 100):
            pool = (pool_source or read_pool)() if arm == "A2" else []
            rows, mix = arm_rows(arm, rows, pool, dose, seed)
            base.update(arm=arm, targets=spec["target"], data_mix=mix)
        if len(rows) < MIN_TRAIN_ROWS:
            rec = {**base, "verdict": "no_candidate", "failing": [], "numbers": {},
                   "why": f"{len(rows)} training rows < {MIN_TRAIN_ROWS}"}
            return {**rec, "path": str(write_decision(vi, day, rec, tag))}
        check()
        man = runs / "train.jsonl"
        man.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows))
        os.chmod(man, 0o600)
        if arm in SP_ARMS:
            base["dataset_sha256"] = dataset_sha(man)
            base["data_mix"]["steps"] = steps or train_steps(len(rows))
        tr = trainer(man, steps or train_steps(len(rows)), runs / "lora")
        base["train"] = tr
        if not tr.get("keys_ok"):
            rec = {**base, "verdict": "no_candidate", "failing": [], "numbers": {}, "why": "adapter keys not loaded"}
            return {**rec, "path": str(write_decision(vi, day, rec, tag))}
        check()
        sys.path.insert(0, str(vi))
        from eval import gate as G
        proto = G.load_protocol()
        items = gate_items(vi, r)
        if arm in SP_ARMS:
            base["eval_guard"] = no_synthetic_in_eval(vi, items, rows)
        if champion is None:
            sys.path.insert(0, str(r / "lab"))
            from coachlab.ledger import Ledger
            ch = Ledger(r / "state/asr").champion()
        else:
            ch = champion()
        champ = evaluator(vi, r, ch.get("adapter"), proto, items)
        check()
        chall = evaluator(vi, r, str(runs / "lora/adapter"), proto, items)
        aap = vi / "board/aa.json"
        aa = (json.loads(aap.read_text()) if aap.exists() else {}).get("asr")
        d = G.decide("asr", champ, chall, aa, proto)
        if arm in SP_ARMS and sp_shares(vi, arm)["forgetting_veto"]:
            fv = forgetting_veto(champ, chall, aa)
            d = {**d, "failing": d["failing"] + fv, "decision": "reject" if fv else d["decision"]}
        rec = {**base, "verdict": "would_promote" if d["decision"] == "promote" else "would_not", "failing": d["failing"],
               "numbers": d["numbers"], "protocol_sha256": d["protocol_sha256"], "champion": ch.get("id", "base"),
               "n_gate_items": len(items)}
        if arm in SP_ARMS and rec["verdict"] == "would_promote" and not rec["failing"]:
            rec["confirm"] = confirm_handoff(vi, rec, arm, day, sp_shares(vi, arm))
        return {**rec, "path": str(write_decision(vi, day, rec, tag))}
    finally:
        for x in voice_rows:
            Path(x["audio"]).unlink(missing_ok=True)


def voice(r: Path, deadline: str | None, vi_arg: str | None = None, arm: str = "A1", dose: float = 100) -> int:
    rec = voice_cycle(r, vi_root(vi_arg), check=deadline_check(deadline), arm=arm, dose=dose)
    print(json.dumps({k: rec.get(k) for k in ("verdict", "failing", "voice_min", "voice_used", "rows_dictation", "rows_voice",
                                              "arm", "data_mix", "path")}))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "gate", "voice"])
    ap.add_argument("--vi-root")
    ap.add_argument("--arm", choices=list(ARM_IDS), default="A1", help="voice: A1 decoder, A2 C-pool control, A3 encoder+decoder, "
                    "S0/S25/S50/S75 synthetic share, P0/P10/P25 general replay share")
    ap.add_argument("--dose", type=float, default=100, help="voice: percent of the labelled minutes (25/50/100)")
    ap.add_argument("--root")
    ap.add_argument("--deadline", help="HH:MM local")
    ap.add_argument("--no-gpu", action="store_true")
    a = ap.parse_args(argv)
    r = store.root(a.root)
    lockf = open(r / "asr/.nightly.lock", "a+")
    try:
        fcntl.flock(lockf, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("another ASR nightly holds the lock"); return 3
    if a.cmd == "voice":
        gl = None
        if os.environ.get("ASR_TRAIN_LOCKED") != "1" and Path(GPU_LOCK).parent.exists():
            gl = open(GPU_LOCK, "a")
            fcntl.flock(gl, fcntl.LOCK_EX)
        return voice(r, a.deadline, a.vi_root, a.arm, a.dose)
    return run(r, a.deadline, not a.no_gpu) if a.cmd == "run" else gate(r, a.deadline)


if __name__ == "__main__":
    sys.exit(main())
