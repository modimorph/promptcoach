from __future__ import annotations

import json
import re
import subprocess
import urllib.parse
import urllib.request

from . import textops as T


def masked(text: str) -> str:
    for s in sorted(set(T.protected_spans(text)), key=len, reverse=True):
        text = text.replace(s, "X")
    return text


def per_100w(errors: int, text: str) -> float:
    return 100.0 * errors / max(1, len(re.findall(r"[A-Za-z']+", text)))


class LanguageToolHTTP:
    def __init__(self, url: str = "http://127.0.0.1:8010", lang: str = "en-US", disabled: str = "WHITESPACE_RULE"):
        self.url, self.lang, self.disabled = url.rstrip("/"), lang, disabled

    def count(self, text: str) -> int | None:
        data = urllib.parse.urlencode({"text": masked(text), "language": self.lang, "disabledRules": self.disabled}).encode()
        try:
            r = json.loads(urllib.request.urlopen(self.url + "/v2/check", data, timeout=30).read())
        except Exception:
            return None
        return len(r.get("matches", []))


class CommandCounter:
    def __init__(self, cmd: list[str], line_regex: str):
        self.cmd, self.rx = cmd, re.compile(line_regex)

    def count(self, text: str) -> int | None:
        try:
            p = subprocess.run(self.cmd, input=masked(text), capture_output=True, text=True, timeout=30)
        except Exception:
            return None
        return sum(1 for l in (p.stdout + p.stderr).splitlines() if self.rx.search(l))


class Harper:
    def __init__(self, exe: str = "harper-cli", dialect: str = "us", ignore: str = ""):
        self.cmd = [exe, "lint", "--format", "json", "--no-color", "-d", dialect]
        if ignore:
            self.cmd += ["--ignore", ignore]

    def count(self, text: str) -> int | None:
        try:
            p = subprocess.run(self.cmd, input=masked(text), capture_output=True, text=True, timeout=30)
            return sum(int(f.get("lint_count", 0)) for f in json.loads(p.stdout))
        except Exception:
            return None


def make(cfg: dict):
    g = cfg.get("grammar", {})
    b = g.get("backend", "none")
    if b == "harper":
        return Harper(g.get("exe", "harper-cli"), g.get("dialect", "us"), g.get("ignore", ""))
    if b == "languagetool":
        return LanguageToolHTTP(g.get("url", "http://127.0.0.1:8010"), g.get("lang", "en-US"))
    if b == "command":
        return CommandCounter(list(g["cmd"]), g["line_regex"])
    return None
