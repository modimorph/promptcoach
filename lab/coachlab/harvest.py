from __future__ import annotations

import argparse
import glob
import hashlib
import json
import re
import sys
from pathlib import Path

from . import config as C
from . import schema

PASTE_RE = re.compile(r"<pasted_content\b[^>]*>.*?</pasted_content>", re.S)
PASTE_OPEN_RE = re.compile(r"<pasted_content\b[^>]*>.*\Z", re.S)
IMAGE_RE = re.compile(r"\[Image(?: #\d+|: [^\]]*)\]")
CMD_ARGS_RE = re.compile(r"<command-args>(.*?)</command-args>", re.S)
SKIP_PREFIXES = ("This session is being continued", "[Request interrupted", "<local-command", "<bash-",
                 "<task-notification", "Caveat:", "<system-reminder", "[SYSTEM NOTIFICATION")


def turn_text(d: dict) -> tuple[str | None, dict]:
    flags = {"had_paste": False, "slash": False, "had_image": False}
    ct = (d.get("message") or {}).get("content")
    if isinstance(ct, list):
        if any(isinstance(x, dict) and x.get("type") == "tool_result" for x in ct):
            return None, flags
        flags["had_image"] = any(isinstance(x, dict) and x.get("type") == "image" for x in ct)
        ct = "\n".join(x.get("text", "") for x in ct if isinstance(x, dict) and x.get("type") == "text")
    if not isinstance(ct, str):
        return None, flags
    s = ct.strip()
    if s.startswith("<command-") or s.startswith("<command-message>"):
        m = CMD_ARGS_RE.search(s)
        s = (m.group(1) if m else "").strip()
        flags["slash"] = True
    if PASTE_RE.search(s) or PASTE_OPEN_RE.search(s):
        flags["had_paste"] = True
        s = PASTE_OPEN_RE.sub("", PASTE_RE.sub(" ", s))
    if IMAGE_RE.search(s):
        flags["had_image"] = True
        s = IMAGE_RE.sub(" ", s)
    s = re.sub(r"[ \t]+\n", "\n", s).strip()
    if not s or s.startswith(SKIP_PREFIXES):
        return None, flags
    return s, flags


def is_own_prompt(d: dict, cfg_h: dict) -> bool:
    if d.get("type") != "user" or d.get("isSidechain") or d.get("isMeta"):
        return False
    if (d.get("origin") or {}).get("kind") not in set(cfg_h.get("origins", ["human"])):
        return False
    if any(x in (d.get("cwd") or "") for x in cfg_h.get("exclude_cwd", [])):
        return False
    return d.get("entrypoint", "cli") in set(cfg_h.get("entrypoints", ["cli"]))


def harvest_transcripts(pattern: str, cfg_h: dict) -> tuple[list[dict], dict]:
    rows, stats = {}, {"files": 0, "user_lines": 0, "kept": 0, "pasted_cut": 0, "bad_json": 0}
    min_ts = schema.parse_ts(cfg_h["min_ts"]) if cfg_h.get("min_ts") else None
    max_ts = schema.parse_ts(cfg_h["max_ts"]) if cfg_h.get("max_ts") else None
    for f in glob.glob(pattern, recursive=True):
        if "/subagents/" in f:
            continue
        stats["files"] += 1
        try:
            fh = open(f, encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                if '"user"' not in line[:400]:
                    continue
                try:
                    d = json.loads(line)
                except Exception:
                    stats["bad_json"] += 1
                    continue
                if d.get("type") != "user":
                    continue
                stats["user_lines"] += 1
                if not is_own_prompt(d, cfg_h):
                    continue
                ts = d.get("timestamp", "")
                if min_ts or max_ts:
                    try:
                        t = schema.parse_ts(ts)
                    except Exception:
                        continue
                    if (min_ts and t < min_ts) or (max_ts and t > max_ts):
                        continue
                text, fl = turn_text(d)
                if text is None:
                    continue
                stats["pasted_cut"] += fl["had_paste"]
                uid = d.get("uuid") or hashlib.sha1((f + ts + text).encode()).hexdigest()
                rows[uid] = {"uid": uid, "ts": ts, "session": d.get("sessionId", ""), "cwd": d.get("cwd", ""),
                             "prompt_source": d.get("promptSource") or ("slash" if fl["slash"] else ""),
                             "text": text, "origin": "claude_code", **fl}
    out = sorted(rows.values(), key=lambda r: r["ts"])
    stats["kept"] = len(out)
    return out, stats


def harvest_events(events_dir: Path, single_file: Path | None = None) -> tuple[list[dict], list]:
    files = sorted(Path(events_dir).glob("events-*.jsonl")) if Path(events_dir).exists() else []
    if single_file and Path(single_file).exists():
        files.append(Path(single_file))
    return schema.read_events(files)


def write_jsonl(path: Path, rows) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    n = 0
    with open(tmp, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += 1
    tmp.replace(path)
    return n


def read_jsonl(path) -> list[dict]:
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    cfg = C.load(a.config)
    out = Path(a.out) if a.out else C.P(cfg["paths"]["data_dir"]) / "harvest"
    rows, st = harvest_transcripts(str(C.P(cfg["paths"]["transcripts_glob"])), cfg["harvest"])
    evs, rej = harvest_events(C.P(cfg["paths"]["events_dir"]), C.P(cfg["paths"]["data_dir"]) / "events.jsonl")
    mx = cfg["harvest"].get("max_ts") or ""
    if mx:
        evs = [e for e in evs if schema.parse_ts(e["ts"]) <= schema.parse_ts(mx)]
    write_jsonl(out / "prompts.jsonl", rows)
    write_jsonl(out / "events.jsonl", evs)
    st.update(events=len(evs), event_rejects=len(rej))
    (out / "harvest_stats.json").write_text(json.dumps(st, indent=1))
    print(json.dumps(st))
    return 0


if __name__ == "__main__":
    sys.exit(main())
