#!/usr/bin/env python3
import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

PORT = 8085
WIN_ROOT = r"C:\cluster\prompt-coach"
WIN_MODELS = r"C:\models\prompt-coach"
BASE_Q4 = WIN_MODELS + r"\qwen3.5-4b\gguf\Qwen3.5-4B-Q4_K_M.gguf"
PS = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
ID_RE = re.compile(r"^lora-(?P<period>.+)-(?P<arm>[a-z0-9]+)-(?P<hash>[0-9a-f]{6})$")


def wsl(p: str) -> Path:
    return Path("/mnt/" + p[0].lower() + p[2:].replace("\\", "/"))


def default_sh(cmd: list[str], timeout: int = 240) -> tuple[int, str]:
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return r.returncode, (r.stdout + r.stderr)[-400:]


def default_http(url: str, body: dict | None = None, timeout: int = 60) -> tuple[int, dict]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
        try:
            return r.status, json.loads(raw)
        except ValueError:
            return r.status, {"raw": raw[:200].decode("utf-8", "replace")}


class Fail(Exception):
    def __init__(self, rc: int, msg: str):
        super().__init__(msg)
        self.rc = rc


class Hook:
    def __init__(self, serve_dir: Path, models_dir: Path, base_gguf: str = BASE_Q4, port: int = PORT,
                 hosts=("127.0.0.1", "100.100.0.10"), sh=default_sh, http=default_http, sleep=time.sleep,
                 convert_cmd: list[str] | None = None, log=print):
        self.serve_dir, self.models_dir, self.base_gguf, self.port = Path(serve_dir), Path(models_dir), base_gguf, port
        self.hosts, self.sh, self.http, self.sleep, self.convert_cmd, self.log = hosts, sh, http, sleep, convert_cmd, log
        self.arm = self.serve_dir / "arm-default.txt"

    def plan(self, cid: str) -> tuple[str, str]:
        if cid == "base":
            return self.base_gguf, ""
        m = ID_RE.match(cid)
        if not m:
            raise Fail(2, f"cannot read period from id {cid!r}")
        period = m["period"]
        d, wd = self.models_dir / "challenger" / period, WIN_MODELS + "\\challenger\\" + period
        if not (d / "lora-f16.gguf").exists() and not (d / "merged-f16.gguf").exists():
            self.convert(period, d)
        mode = self.mode(d)
        self.log(f"promote: period {period} mode {mode}")
        if mode == "lora":
            if not (d / "lora-f16.gguf").exists():
                raise Fail(3, f"MODE=lora but {d}/lora-f16.gguf is missing")
            return self.base_gguf, f"--lora {wd}\\lora-f16.gguf"
        if mode == "merged":
            for n in ("merged-Q4_K_M.gguf", "merged-f16.gguf"):
                if (d / n).exists():
                    return f"{wd}\\{n}", ""
            raise Fail(3, f"MODE=merged but no merged GGUF in {d}")
        raise Fail(4, f"MODE={mode}: no GGUF form to serve (SGLang is not wired to this hook)")

    def mode(self, d: Path) -> str:
        pj = d / "parity.json"
        if pj.exists():
            return str(json.loads(pj.read_text()).get("mode", "")).strip()
        return "lora" if (d / "lora-f16.gguf").exists() else "merged"

    def convert(self, period: str, d: Path):
        if not self.convert_cmd:
            raise Fail(3, f"no GGUF in {d} and no converter configured")
        self.log(f"promote: no GGUF for {period}, running convert")
        rc, out = self.sh(self.convert_cmd + [period, str(d)], timeout=3000)
        if rc:
            raise Fail(5, f"convert rc={rc}: {out}")

    def write_arm(self, model: str, flags: str):
        if self.arm.exists():
            self.arm.replace(self.arm.with_name("arm-default.txt.prev"))
        tmp = self.arm.with_name("arm-default.txt.tmp")
        tmp.write_text(f"{model}\n" + (f"{flags}\n" if flags else "") + f"PORT {self.port}\nALIAS coach\n", encoding="ascii", newline="\n")
        tmp.replace(self.arm)

    def restore_arm(self):
        prev = self.arm.with_name("arm-default.txt.prev")
        if prev.exists():
            prev.replace(self.arm)

    def restart(self):
        rc, out = self.sh([PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", WIN_ROOT + r"\serve\coach-restart.ps1",
                           "-Port", str(self.port)])
        if rc:
            raise Fail(6, f"restart rc={rc}: {out}")

    def bluegreen(self, model: str, flags: str):
        cmd = [PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", WIN_ROOT + r"\serve\coach-bluegreen.ps1",
               "-Model", model] + (["-Flags", flags] if flags else [])
        rc, out = self.sh(cmd, timeout=600)
        if rc:
            raise Fail(6, f"bluegreen rc={rc}: {out}")

    def check(self, wait_s: int = 150):
        err = "no host answered"
        end = time.monotonic() + wait_s
        while True:
            for h in self.hosts:
                base = f"http://{h}:{self.port}"
                try:
                    st, _ = self.http(base + "/health", None, 5)
                    if st == 200:
                        body = {"model": "coach", "max_tokens": 64, "temperature": 0.2, "stream": False,
                                "chat_template_kwargs": {"enable_thinking": False},
                                "messages": [{"role": "system", "content": "Rewrite the user's text as a clearer prompt. Output only the rewrite."},
                                             {"role": "user", "content": "pls fix the bug in my login page its broken"}]}
                        st, j = self.http(base + "/v1/chat/completions", body, 60)
                        txt = (((j.get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip()
                        if st == 200 and txt:
                            return base
                        err = f"{base}: rewrite empty or http {st}"
                except Exception as e:      # noqa: BLE001  (server still loading, refused, timeout)
                    err = f"{base}: {e}"
            if time.monotonic() >= end:
                raise Fail(7, f"health check failed: {err}")
            self.sleep(3)

    def run(self, cid: str) -> int:
        try:
            model, flags = self.plan(cid)
        except Fail as e:
            self.log(f"promote FAIL rc={e.rc}: {e}")
            return e.rc
        self.write_arm(model, flags)
        if (self.serve_dir / "arms.json").exists():
            try:
                self.bluegreen(model, flags)
                where = self.check()
                self.log(f"promote OK (blue-green): {cid} served at {where}; arm {model} {flags}")
                return 0
            except Fail as e:
                self.log(f"promote FAIL rc={e.rc}: {e}; old server kept serving")
                self.restore_arm()
                return e.rc
        try:
            self.restart()
            where = self.check()
            self.log(f"promote OK: {cid} served at {where}; arm {model} {flags}")
            return 0
        except Fail as e:
            self.log(f"promote FAIL rc={e.rc}: {e}; restoring previous arm")
            self.restore_arm()
            try:
                self.restart()
            except Fail as e2:
                self.log(f"restore restart failed: {e2}")
            return e.rc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--adapter", default="")
    ap.add_argument("--id", required=True)
    ap.add_argument("--base", default="")
    ap.add_argument("--root", default=str(wsl(WIN_ROOT)))
    a = ap.parse_args(argv)
    root = Path(a.root)
    conv = ["bash", str(root / "ops/pc/convert_one.sh")] if (root / "ops/pc/convert_one.sh").exists() else None
    return Hook(root / "serve", wsl(WIN_MODELS), convert_cmd=conv).run(a.id)


if __name__ == "__main__":
    sys.exit(main())
