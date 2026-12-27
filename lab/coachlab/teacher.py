from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

from . import config as C
from . import textops as T
from .harvest import read_jsonl

LAB = Path(__file__).resolve().parent.parent


def system_prompt(name: str = "teacher_json") -> str:
    from . import prompts as PR
    return PR.rewrite_system() + "\n" + (LAB / "prompts" / f"{name}.txt").read_text().strip()


def cache_version(version: str) -> str:
    import hashlib
    return f"{version}+{hashlib.sha256(system_prompt().encode()).hexdigest()[:8]}"


def check(original: str, rewrite: str, max_edit: float) -> str | None:
    if not rewrite.strip():
        return "empty"
    if "<think>" in rewrite:
        return "think_tag"
    if T.PREAMBLE.match(rewrite) and not T.PREAMBLE.match(original):
        return "preamble"
    lr = T.len_ratio(original, rewrite)
    if lr > 2.0 or lr < 0.4:
        return "length"
    if T.edit_ratio(original, rewrite) > max_edit:
        return "edit_ratio"
    if T.missing_spans(original, rewrite):
        return "protected_span"
    return None


def parse(txt: str) -> dict:
    txt = re.sub(r"<think>.*?</think>", "", txt, flags=re.S).strip()
    m = re.search(r"\{.*\}", txt, re.S)
    if not m:
        raise ValueError("no JSON")
    d = json.loads(m.group(0))
    if not isinstance(d.get("rewrite"), str):
        raise ValueError("no rewrite field")
    return {"rewrite": d["rewrite"], "changed": bool(d.get("changed", d["rewrite"] != ""))}


def http_ask(base_url: str, model: str, timeout: int = 300):
    def ask(system: str, user: str) -> str:
        body = {"model": model, "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "temperature": 0.2, "max_tokens": 2048, "chat_template_kwargs": {"enable_thinking": False}}
        req = urllib.request.Request(base_url.rstrip("/") + "/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        return json.loads(urllib.request.urlopen(req, timeout=timeout).read())["choices"][0]["message"]["content"]
    return ask


def run(prompts: list[dict], cache_path: Path, ask, version: str, max_n: int, max_edit: float,
        deadline: float | None = None, tries: int = 2) -> dict:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    version = cache_version(version)
    done = {(r["pid"], r["teacher_version"]) for r in read_jsonl(cache_path)}
    sysm = system_prompt()
    st = {"asked": 0, "ok": 0, "rejected": {}, "errors": 0, "skipped_cached": 0}
    with open(cache_path, "a", encoding="utf-8") as f:
        for r in prompts:
            if (r["pid"], version) in done:
                st["skipped_cached"] += 1
                continue
            if st["asked"] >= max_n or (deadline and time.time() > deadline):
                break
            st["asked"] += 1
            out, err = None, ""
            for _ in range(tries):
                try:
                    out = parse(ask(sysm, r["text"]))
                    break
                except Exception as e:
                    err = str(e)[:120]
            if out is None:
                st["errors"] += 1
                row = {"pid": r["pid"], "teacher_version": version, "ok": False, "reason": "error:" + err}
            else:
                if not out["changed"]:
                    out["rewrite"] = r["text"]
                why = check(r["text"], out["rewrite"], max_edit)
                row = {"pid": r["pid"], "teacher_version": version, "rewrite": out["rewrite"],
                       "changed": out["changed"] and not T.unchanged(r["text"], out["rewrite"]), "ok": why is None, "reason": why}
                if why:
                    st["rejected"][why] = st["rejected"].get(why, 0) + 1
                else:
                    st["ok"] += 1
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
    return st


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--prompts", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--max", type=int)
    a = ap.parse_args(argv)
    cfg = C.load(a.config)
    t = cfg["teacher"]
    st = run(read_jsonl(a.prompts), Path(a.cache), http_ask(t["base_url"], t["model"]), t["version"],
             a.max or t["max_per_period"], t["max_edit_ratio"])
    print(json.dumps(st))
    return 0


if __name__ == "__main__":
    sys.exit(main())
