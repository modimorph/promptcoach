from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import importlib
import json
import os
import sys
from pathlib import Path
from typing import Callable

from . import gate as G

USED_PATH = G.EVAL_DIR / "locked_used.json"


class AlreadyUsedError(RuntimeError):
    pass


class ManifestMismatchError(RuntimeError):
    pass


def _now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _claim(used_path: Path, info: dict) -> None:
    try:
        fd = os.open(str(used_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        raise AlreadyUsedError(f"locked sets already used: {used_path} exists. final.py runs once.")
    with os.fdopen(fd, "w") as f:
        json.dump({**info, "status": "started", "started_at": _now()}, f, indent=1)


def _write(used_path: Path, rec: dict) -> None:
    tmp = used_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(rec, indent=1, default=str))
    os.replace(tmp, used_path)


def run(scorer: Callable[[dict, Path], dict], manifest_sha: str, aa: dict | None = None, *,
        locked_dir: Path | None = None, used_path: Path | None = None, protocol: dict | None = None) -> dict:
    locked_dir = Path(locked_dir or G.LOCKED_DIRS[0])
    used_path = Path(used_path or USED_PATH)
    proto = protocol if protocol is not None else G.load_protocol()
    info = {"protocol_sha256": proto["_sha256"], "manifest_sha256_expected": manifest_sha, "locked_dir": str(locked_dir)}
    _claim(used_path, info)
    rec = {**json.loads(used_path.read_text())}
    try:
        raw = (locked_dir / "MANIFEST.json").read_bytes()
        got = hashlib.sha256(raw).hexdigest()
        rec["manifest_sha256"] = got
        if got != manifest_sha.lower():
            raise ManifestMismatchError(f"MANIFEST sha256 {got[:12]} != expected {manifest_sha[:12]}")
        scores = scorer(json.loads(raw), locked_dir)
        results = {}
        for model, sc in scores.items():
            results[model] = G.decide(model, sc.get("champion"), sc.get("challenger"),
                                      (aa or {}).get(model), protocol=proto, stage="final")
        rec.update(status="done", finished_at=_now(), results=results)
    except Exception as e:
        rec.update(status="aborted", finished_at=_now(), error=f"{type(e).__name__}: {e}")
        _write(used_path, rec)
        raise
    _write(used_path, rec)
    return rec


def _load_scorer(spec: str):
    mod, _, fn = spec.partition(":")
    if not fn:
        raise SystemExit("--scorer must be module:function")
    return getattr(importlib.import_module(mod), fn)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="one-time day-7 scorer on the locked sets")
    ap.add_argument("--scorer", required=True, help="module:function(manifest, locked_dir) -> per-model scores")
    ap.add_argument("--manifest-sha", required=True)
    ap.add_argument("--aa", default=str(G.ROOT / "board" / "aa.json"))
    a = ap.parse_args(argv)
    aa = json.loads(Path(a.aa).read_text()) if Path(a.aa).is_file() else None
    try:
        rec = run(_load_scorer(a.scorer), a.manifest_sha, aa)
    except AlreadyUsedError as e:
        print(f"REFUSED: {e}", file=sys.stderr)
        return 2
    summary = {m: {"decision": r["decision"], "failing": r["failing"]} for m, r in rec.get("results", {}).items()}
    print(json.dumps({"status": rec["status"], "results": summary}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
