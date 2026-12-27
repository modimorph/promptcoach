from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import config as C
from .harvest import read_jsonl, write_jsonl

SECRET_RES = [
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S)),
    ("anthropic_openai", re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_-]{20,}")),
    ("github", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})")),
    ("aws_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("slack", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("google", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("huggingface", re.compile(r"\bhf_[A-Za-z0-9]{30,}\b")),
    ("xai", re.compile(r"\bxai-[A-Za-z0-9]{30,}\b")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}")),
    ("bearer", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{16,}")),
    ("stripe", re.compile(r"\b[srp]k_(?:live|test)_[A-Za-z0-9]{16,}")),
    ("gitlab", re.compile(r"\bglpat-[A-Za-z0-9_-]{20,}")),
    ("basic_auth", re.compile(r"(?i)\bbasic\s+[A-Za-z0-9+/]{16,}={0,2}")),
    ("kv_secret", re.compile(r"(?i)(?<![A-Za-z0-9])((?:[A-Za-z0-9]+[_-])*(?:api[_-]?key|secret|token|passw(?:or)?d|pwd|"
                             r"access[_-]?key|private[_-]?key|auth)(?:[_-][A-Za-z0-9]+)*)(\s*[:=]\s*)(['\"]?)[^\s'\"]{8,}\3")),
    ("url_creds", re.compile(r"(?<=://)[^/\s:@]+:[^/\s@]+(?=@)")),
]


def redact_regex(text: str) -> tuple[str, list[str]]:
    hits = []
    for name, rx in SECRET_RES:
        def sub(m, name=name):
            hits.append(name)
            if name == "kv_secret":
                return f"{m.group(1)}{m.group(2)}[REDACTED]"
            return f"[REDACTED:{name}]"
        text = rx.sub(sub, text)
    return text, hits


def gitleaks_scan(texts: list[str], binary: str) -> dict[int, list[str]] | None:
    exe = shutil.which(os.path.expanduser(binary)) or (os.path.expanduser(binary) if Path(os.path.expanduser(binary)).exists() else None)
    if not exe:
        return None
    with tempfile.TemporaryDirectory() as td:
        src, rep = Path(td) / "batch.txt", Path(td) / "rep.json"
        src.write_text("\n".join(t.replace("\n", " ⁣ ") for t in texts) + "\n", encoding="utf-8")
        subprocess.run([exe, "dir", str(src), "--no-banner", "--report-format", "json", "--report-path", str(rep),
                        "--exit-code", "0", "--log-level", "error"], capture_output=True, text=True, timeout=600)
        found = json.loads(rep.read_text() or "[]") if rep.exists() else []
    out: dict[int, list[str]] = {}
    for f in found:
        i = int(f.get("StartLine", 0)) - 1
        if 0 <= i < len(texts) and f.get("Secret"):
            out.setdefault(i, []).append(f["Secret"].replace(" ⁣ ", "\n"))
    return out


def redact_batch(texts: list[str], gitleaks_bin: str | None) -> tuple[list[str], list[int], dict]:
    stats = {"regex_hits": 0, "gitleaks_hits": 0, "quarantined": 0, "gitleaks": "missing"}
    out = []
    for t in texts:
        r, h = redact_regex(t)
        stats["regex_hits"] += len(h)
        out.append(r)
    quarantined = []
    if gitleaks_bin:
        g = gitleaks_scan(out, gitleaks_bin)
        if g is not None:
            stats["gitleaks"] = "ran"
            for i, secrets in g.items():
                for s in secrets:
                    stats["gitleaks_hits"] += 1
                    out[i] = out[i].replace(s, "[REDACTED:gitleaks]")
            g2 = gitleaks_scan(out, gitleaks_bin) or {}
            quarantined = sorted(g2)
            stats["quarantined"] = len(quarantined)
    return out, quarantined, stats


CODE_LINE = re.compile(r"(^\s{4,}\S|^\t|[;{}]\s*$|^\s*(def|class|import|from|return|const|let|var|function|if|for|while)\b.*[:(={]|=>|</?\w+[^>]*>|^\s*#include|^\s*[$>]{1,3}\s)")
LOG_LINE = re.compile(r"(\b\d{2}:\d{2}:\d{2}\b|^Traceback|^\s*File \".*\", line \d+|\b(ERROR|WARN|INFO|DEBUG)\b|^\s*at .+\(.+:\d+\)|^\s*\[\d+/\d+\]|^\S+@\S+:.*\$ )")
FENCE = re.compile(r"```.*?(```|\Z)", re.S)


def classify(text: str, c: dict) -> str | None:
    if len(text) > c["max_chars"]:
        return "too_long"
    lines = [l for l in text.splitlines() if l.strip()]
    if len(lines) > c["max_lines"]:
        return "too_many_lines"
    no_code = FENCE.sub(" ", text)
    words = re.findall(r"[A-Za-zÀ-ɏ']+", no_code)
    if len(words) < c["min_words"]:
        return "code_dump" if FENCE.search(text) else "too_short"
    if any(len(tok) > c["max_token_chars"] for tok in text.split()):
        return "blob"
    if len(lines) >= 3:
        code = sum(bool(CODE_LINE.search(l)) for l in lines) / len(lines)
        if code > c["max_code_line_ratio"]:
            return "code_dump"
        logs = sum(bool(LOG_LINE.search(l)) for l in lines) / len(lines)
        if logs > 0.3:
            return "tool_output"
    letters = sum(ch.isalpha() for ch in text)
    if letters / max(1, len(text.replace(" ", ""))) < 0.5:
        return "non_text"
    return None


def is_pasted_like(text: str, c: dict) -> bool:
    r = classify(text, c)
    return r is not None and r != "too_short"


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", "", text.lower())).strip()


def shingles(s: str, k: int = 5) -> set[str]:
    return {s[i:i + k] for i in range(max(1, len(s) - k + 1))}


def minhash(sh: set[str], n: int = 64) -> list[int]:
    hs = [int.from_bytes(hashlib.blake2b(x.encode(), digest_size=8).digest(), "big") for x in sh]
    M = (1 << 61) - 1
    return [min(((a * h + b) % M) for h in hs) for a, b in _PERMS[:n]]


_PERMS = [(2 * i + 1 + (i * 7919) % 1000003, (i * 104729) % 1000033) for i in range(64)]


def jaccard(a: set, b: set) -> float:
    return len(a & b) / max(1, len(a | b))


def dedupe(rows: list[dict], thr: float, key: str = "text") -> tuple[list[dict], int]:
    rows = sorted(rows, key=lambda r: r.get("ts", ""), reverse=True)
    seen_exact, kept, kept_sh, buckets, dropped = set(), [], [], {}, 0
    for r in rows:
        n = norm(r[key])
        if n in seen_exact:
            dropped += 1
            continue
        sh = shingles(n)
        mh = minhash(sh)
        bands = [(b, tuple(mh[b * 4:(b + 1) * 4])) for b in range(16)]
        cands = {j for bd in bands for j in buckets.get(bd, ())}
        if any(jaccard(sh, kept_sh[j]) >= thr for j in cands):
            dropped += 1
            continue
        seen_exact.add(n)
        idx = len(kept)
        kept.append(r)
        kept_sh.append(sh)
        for bd in bands:
            buckets.setdefault(bd, []).append(idx)
    return sorted(kept, key=lambda r: r.get("ts", "")), dropped


def clean_prompts(rows: list[dict], c: dict, gitleaks_bin: str | None) -> tuple[list[dict], dict]:
    st = {"in": len(rows), "drop": {}}
    keep = []
    for r in rows:
        why = classify(r["text"], c)
        if why:
            st["drop"][why] = st["drop"].get(why, 0) + 1
        else:
            keep.append(dict(r))
    texts, quar, rs = redact_batch([r["text"] for r in keep], gitleaks_bin)
    st.update(rs)
    for r, t in zip(keep, texts):
        r["redacted"] = t != r["text"]
        r["text"] = t
    keep = [r for i, r in enumerate(keep) if i not in set(quar)]
    keep, nd = dedupe(keep, c["near_dup_jaccard"])
    st["dupes"] = nd
    st["out"] = len(keep)
    for r in keep:
        r["pid"] = hashlib.sha1(norm(r["text"]).encode()).hexdigest()[:16]
    return keep, st


EVENT_META = {"id", "ts", "source", "app", "decision", "model_version", "field_role", "arm", "trigger", "write_method", "prompt_version"}


def clean_events(evs: list[dict], gitleaks_bin: str | None) -> tuple[list[dict], dict]:
    slots = [(k, f) for k, e in enumerate(evs) for f, v in e.items() if isinstance(v, str) and f not in EVENT_META]
    LIST_TEXT = {"versions": ("text",), "segments": ("original", "rewrite")}
    lslots = [(k, f, i, kk) for k, e in enumerate(evs) for f, kks in LIST_TEXT.items() if isinstance(e.get(f), list)
              for i, it in enumerate(e[f]) if isinstance(it, dict) for kk in kks if isinstance(it.get(kk), str)]
    texts = [evs[k][f] for k, f in slots] + [evs[k][f][i][kk] for k, f, i, kk in lslots]
    red, quar, st = redact_batch(texts, gitleaks_bin)
    bad = {(slots + [(x[0], x[1]) for x in lslots])[i][0] for i in quar}
    new = [dict(e) for e in evs]
    for k, f, i, kk in lslots:
        new[k][f] = [dict(x) if isinstance(x, dict) else x for x in new[k][f]]
    for (k, f), t in zip(slots, red):
        new[k][f] = t
    for (k, f, i, kk), t in zip(lslots, red[len(slots):]):
        new[k][f][i][kk] = t
    out = [e for k, e in enumerate(new) if k not in bad]
    st["in"], st["out"] = len(evs), len(out)
    return out, st


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    a = ap.parse_args(argv)
    cfg = C.load(a.config)
    d = C.P(cfg["paths"]["data_dir"])
    gl = cfg["clean"].get("gitleaks")
    prompts, sp = clean_prompts(read_jsonl(d / "harvest" / "prompts.jsonl"), cfg["clean"], gl)
    events, se = clean_events(read_jsonl(d / "harvest" / "events.jsonl"), gl)
    write_jsonl(d / "clean" / "prompts.jsonl", prompts)
    write_jsonl(d / "clean" / "events.jsonl", events)
    st = {"prompts": sp, "events": se}
    (d / "clean" / "clean_stats.json").write_text(json.dumps(st, indent=1))
    print(json.dumps(st))
    return 0


if __name__ == "__main__":
    sys.exit(main())
