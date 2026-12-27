#!/usr/bin/env python3
'verify_eval: evaluator lock check .'
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOCK_PATHS = ("eval/", "eval/sets/", "eval/locked/MANIFEST.json", "queue/promote.py", "queue/verify_eval.py",
              "queue/arms.toml")
SKIP_DIRS = ("eval/locked",)
SKIP_NAMES = ("__pycache__",)
SKIP_SUFFIXES = (".pyc",)
EXPECTED_REL = "state/lock/EXPECTED.sha256"
STATUS_REL = "state/lock"
LOG_NAME = "verify_eval.jsonl"
Y10_DIR = Path(os.environ.get("VI_Y10_DIR", "/opt/vi-eval-ro"))
MISSING = "MISSING"


class VerifyError(RuntimeError):
    pass


def _sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _skipped_dir(rel: str) -> bool:
    rel = rel.rstrip("/")
    return any(rel == s or rel.startswith(s + "/") for s in SKIP_DIRS) or Path(rel).name in SKIP_NAMES


def lock_files(root: Path, paths=LOCK_PATHS) -> list[str]:
    root = Path(root)
    out: set[str] = set()
    for entry in paths:
        rel = entry.rstrip("/")
        p = root / rel
        if entry.endswith("/") or p.is_dir():
            if not p.is_dir():
                out.add(rel + "/")
                continue
            for dirpath, dirnames, filenames in os.walk(p, topdown=True, followlinks=False):
                drel = Path(dirpath).relative_to(root).as_posix()
                dirnames[:] = sorted(d for d in dirnames if not _skipped_dir(f"{drel}/{d}"))
                for fn in filenames:
                    if fn.endswith(SKIP_SUFFIXES):
                        continue
                    out.add(f"{drel}/{fn}")
        else:
            out.add(rel)
    return sorted(out)


def compute(root: Path = ROOT, paths=LOCK_PATHS) -> dict[str, str]:
    root = Path(root)
    res = {}
    for rel in lock_files(root, paths):
        p = root / rel.rstrip("/")
        res[rel] = _sha256_file(p) if p.is_file() else MISSING
    return res


def digest(hashes: dict[str, str]) -> str:
    body = "".join(f"{h}  {r}\n" for r, h in sorted(hashes.items()))
    return hashlib.sha256(body.encode()).hexdigest()


def render_expected(hashes: dict[str, str], when: str = "") -> str:
    lines = [f"# verify_eval expected hashes ({len(hashes)} files){' ' + when if when else ''}",
             f"# digest {digest(hashes)}"]
    lines += [f"{h}  {r}" for r, h in sorted(hashes.items())]
    return "\n".join(lines) + "\n"


def parse_expected(text: str) -> tuple[dict[str, str], str | None]:
    hashes, dig = {}, None
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln:
            continue
        if ln.startswith("#"):
            parts = ln[1:].split()
            if len(parts) == 2 and parts[0] == "digest":
                dig = parts[1].lower()
            continue
        parts = ln.split(None, 1)
        if len(parts) != 2:
            raise VerifyError("malformed line in the expected file")
        h, rel = parts[0], parts[1].strip()
        if h != MISSING and (len(h) != 64 or any(c not in "0123456789abcdef" for c in h.lower())):
            raise VerifyError(f"bad hash for {rel} in the expected file")
        hashes[rel] = h if h == MISSING else h.lower()
    if not hashes:
        raise VerifyError("expected file lists no files")
    if dig is not None and dig != digest(hashes):
        raise VerifyError("expected file digest line does not match its own hash lines")
    return hashes, dig


def _expected_source(root: Path, expected: Path | None) -> tuple[Path, Path | None]:
    if expected is not None:
        return Path(expected), None
    state = Path(root) / EXPECTED_REL
    y10 = Y10_DIR / "EXPECTED.sha256"
    if y10.is_file():
        return y10, state
    return state, None


def verify(root: Path = ROOT, expected: Path | None = None, phase: str = "start", paths=LOCK_PATHS) -> dict:
    root = Path(root)
    res = {"ok": False, "phase": phase, "n_files": 0, "digest": None, "expected_digest": None, "changed": [],
           "added": [], "removed": [], "expected_path": None, "error": None}
    try:
        exp_path, other = _expected_source(root, expected)
        res["expected_path"] = str(exp_path)
        if not exp_path.is_file():
            raise VerifyError(f"no expected hashes at {exp_path} (the lead writes them from Decisions)")
        want, _ = parse_expected(exp_path.read_text())
        res["expected_digest"] = digest(want)
        got = compute(root, paths)
        res["n_files"], res["digest"] = len(got), digest(got)
        res["changed"] = sorted(r for r in set(got) & set(want) if got[r] != want[r])
        res["added"] = sorted(set(got) - set(want))
        res["removed"] = sorted(set(want) - set(got))
        if other is not None and other.is_file():
            try:
                if digest(parse_expected(other.read_text())[0]) != res["expected_digest"]:
                    res["changed"].append(f"{EXPECTED_REL} (differs from the Y10 copy: forged?)")
            except VerifyError:
                res["changed"].append(f"{EXPECTED_REL} (unreadable; Y10 copy used)")
        res["ok"] = not (res["changed"] or res["added"] or res["removed"])
    except (VerifyError, OSError, UnicodeDecodeError) as e:
        res["error"] = f"{type(e).__name__}: {e}"
    return res


def issue_text(r: dict) -> str:
    if r.get("ok"):
        return f"verify_eval {r['phase']} ok ({r['n_files']} files, digest {str(r['digest'])[:12]})"
    if r.get("error"):
        return f"verify_eval {r['phase']} ERROR: {r['error']}"
    parts = [f"{len(r['changed'])} changed", f"{len(r['added'])} added", f"{len(r['removed'])} removed"]
    first = (r["changed"] + r["added"] + r["removed"])[:3]
    return f"verify_eval {r['phase']} MISMATCH: {', '.join(parts)} ({'; '.join(first)})"


def tg_line(r: dict, night: str) -> str:
    return f"voice-improve {night}: evaluator lock check FAILED ({issue_text(r)}). No promotion tonight."


def night_of(now: dt.datetime | None = None) -> str:
    now = now or dt.datetime.now()
    d = now.date() if now.hour >= 12 else now.date() - dt.timedelta(days=1)
    return d.isoformat()


def record(r: dict, night: str, status_dir: Path) -> dict:
    status_dir = Path(status_dir)
    status_dir.mkdir(parents=True, exist_ok=True)
    line = {"t": dt.datetime.now().isoformat(timespec="seconds"), "night": night, "phase": r["phase"],
            "ok": r["ok"], "n_files": r["n_files"], "digest": r["digest"], "expected_digest": r["expected_digest"],
            "changed": r["changed"], "added": r["added"], "removed": r["removed"], "error": r["error"],
            "issue": None if r["ok"] else issue_text(r)}
    with open(status_dir / LOG_NAME, "a") as f:
        f.write(json.dumps(line, sort_keys=True) + "\n")
    sp = status_dir / f"{night}.json"
    try:
        st = json.loads(sp.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        st = {}
    st[r["phase"]] = {"ok": r["ok"], "t": line["t"], "digest": r["digest"], "issue": line["issue"]}
    st["any_fail"] = bool(st.get("any_fail")) or not r["ok"]
    st["promotion_allowed"] = (not st["any_fail"]) and bool(st.get("start", {}).get("ok")) \
        and bool(st.get("end", {}).get("ok"))
    sp.write_text(json.dumps(st, sort_keys=True, indent=1) + "\n")
    return line


def promotion_allowed(night: str, status_dir: Path | None = None) -> bool:
    sp = Path(status_dir or ROOT / STATUS_REL) / f"{night}.json"
    try:
        return bool(json.loads(sp.read_text()).get("promotion_allowed"))
    except (FileNotFoundError, json.JSONDecodeError):
        return False


def _send_tg(text: str, dry: bool) -> str:
    try:
        sys.path.insert(0, str(ROOT / "power"))
        import tg_send  # noqa: E402  (V5's sender; never prints the token)
        return tg_send.send(text, dry=dry)[1]
    except Exception as e:  # noqa: BLE001
        return f"telegram failed: {type(e).__name__}"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--phase", choices=["start", "end"])
    ap.add_argument("--root", default=str(ROOT))
    ap.add_argument("--expected")
    ap.add_argument("--night")
    ap.add_argument("--status-dir")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--tg", action="store_true", help="send the Telegram line on a failure")
    g.add_argument("--tg-dry", action="store_true", help="build the Telegram line, send nothing")
    ap.add_argument("--write-expected", metavar="OUT")
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args(argv)
    root = Path(a.root)
    status_dir = Path(a.status_dir) if a.status_dir else root / STATUS_REL
    night = a.night or night_of()

    if a.write_expected:
        hashes = compute(root)
        Path(a.write_expected).write_text(render_expected(hashes, dt.datetime.now().isoformat(timespec="minutes")))
        print(f"wrote {a.write_expected}: {len(hashes)} files, "
              f"{sum(1 for h in hashes.values() if h == MISSING)} missing, digest {digest(hashes)}")
        return 0
    if a.status:
        ok = promotion_allowed(night, status_dir)
        print(f"night {night}: promotion_allowed={ok}")
        return 0 if ok else 1
    if not a.phase:
        ap.error("--phase is required")
    r = verify(root, Path(a.expected) if a.expected else None, a.phase)
    line = record(r, night, status_dir)
    print(json.dumps({k: line[k] for k in ("night", "phase", "ok", "n_files", "digest", "issue")}, sort_keys=True))
    if not r["ok"] and (a.tg or a.tg_dry):
        print("telegram: " + _send_tg(tg_line(r, night), dry=a.tg_dry))
    return 0 if r["ok"] else (2 if r["error"] else 1)


if __name__ == "__main__":
    sys.exit(main())
