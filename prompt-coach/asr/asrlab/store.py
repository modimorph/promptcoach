import hashlib
import json
import os
from pathlib import Path

DEFAULT_ROOTS = [Path.home() / "cluster/prompt-coach", Path("/mnt/c/cluster/prompt-coach")]
HELDOUT_MOD = 5


def root(arg: str | None = None) -> Path:
    if arg:
        return Path(arg).expanduser()
    if os.environ.get("COACH_ROOT"):
        return Path(os.environ["COACH_ROOT"]).expanduser()
    for r in DEFAULT_ROOTS:
        if (r / "data").is_dir():
            return r
    return DEFAULT_ROOTS[0]


def read_jsonl(p: Path) -> list[dict]:
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def append_jsonl(p: Path, rec: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    new = not p.exists()
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False, sort_keys=True) + "\n")
    if new:
        os.chmod(p, 0o600)


def write_json(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, p)


def events_path(r: Path) -> Path:
    raw = r / "data/events.jsonl"
    return raw if raw.exists() else r / "data/clean/events.jsonl"


def events(r: Path) -> list[dict]:
    return read_jsonl(events_path(r))


def stt_log(r: Path) -> list[dict]:
    return read_jsonl(r / "data/audio/stt-log.jsonl")


def key_of(audio_ref: str) -> str:
    return Path(audio_ref).stem


def clips(r: Path) -> list[dict]:
    out = {}
    for e in events(r):
        ref = e.get("stt_audio_ref")
        if ref:
            out[key_of(ref)] = {"key": key_of(ref), "audio_ref": ref, "raw": e.get("stt_raw") or "", "event_id": e.get("id"),
                                "ts": e.get("ts"), "linked": True, "final_text": e.get("final_text"),
                                "decision": e.get("decision"), "app": e.get("app")}
    for x in stt_log(r):
        if x.get("kind") == "orphan" and x.get("ref"):
            k = key_of(x["ref"])
            out.setdefault(k, {"key": k, "audio_ref": x["ref"], "raw": x.get("raw") or "", "event_id": None,
                               "ts": x.get("staged_at") or x.get("ts"), "linked": False, "final_text": None,
                               "decision": None, "app": None})
    return sorted(out.values(), key=lambda c: c["ts"] or "")


def audio_path(r: Path, audio_ref: str) -> Path:
    return r / "data" / audio_ref


def gold_path(r: Path) -> Path:
    return r / "data/asr/gold.jsonl"


def gold(r: Path) -> dict[str, dict]:
    g = {}
    for x in read_jsonl(gold_path(r)):
        g[x["key"]] = x
    return {k: v for k, v in g.items() if v.get("status") in ("verified", "corrected", "unusable")}


def is_heldout(key: str) -> bool:
    return int(hashlib.sha256(key.encode()).hexdigest(), 16) % HELDOUT_MOD == 0


def heldout_lock(r: Path) -> dict:
    p = r / "data/asr/heldout.lock.json"
    old = json.loads(p.read_text()) if p.exists() else {"keys": {}}
    g = gold(r)
    keys = dict(old["keys"])
    violations = []
    for k, sha in old["keys"].items():
        if k not in g:
            violations.append(f"missing {k}")
        elif hashlib.sha256(g[k]["gold"].encode()).hexdigest() != sha:
            violations.append(f"changed {k}")
    for k, v in g.items():
        if v["status"] != "unusable" and is_heldout(k) and k not in keys:
            keys[k] = hashlib.sha256(v["gold"].encode()).hexdigest()
    lock = {"keys": keys, "sha256": hashlib.sha256(json.dumps(sorted(keys.items())).encode()).hexdigest(),
            "violations": violations}
    if keys != old["keys"]:
        write_json(p, {"keys": keys, "sha256": lock["sha256"]})
    return lock
