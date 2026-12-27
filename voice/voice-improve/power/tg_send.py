#!/usr/bin/env python3
import argparse
import json
import os
import stat
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE / "tg_target.json"
DPAPI_BLOB_WIN = r"C:\cluster\voice-improve\state\tg.token.dpapi"
DPAPI_BLOB_WSL = Path("/mnt/c/cluster/voice-improve/state/tg.token.dpapi")
TOKEN_FILE = Path(os.path.expanduser("~/.vi/tg.token"))
PS = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
DPAPI_PS = ("$ProgressPreference='SilentlyContinue'; Add-Type -AssemblyName System.Security; $b=[IO.File]::ReadAllBytes('%s'); "
            "$p=[Security.Cryptography.ProtectedData]::Unprotect($b,$null,'CurrentUser'); "
            "[Console]::Out.Write([Text.Encoding]::UTF8.GetString($p))")


def _file_token(p: Path) -> tuple[str, str]:
    if not p.exists():
        return "", f"no file {p}"
    st = p.stat()
    if st.st_uid != os.getuid() or stat.S_IMODE(st.st_mode) & 0o077:
        return "", f"{p} must be mode 600 and owned by this user"
    return p.read_text().strip(), f"file {p}"


def _dpapi_token() -> tuple[str, str]:
    if not DPAPI_BLOB_WSL.exists() or not Path(PS).exists():
        return "", "no DPAPI blob"
    try:
        r = subprocess.run([PS, "-NoProfile", "-NonInteractive", "-Command", DPAPI_PS % DPAPI_BLOB_WIN],
                           capture_output=True, text=True, timeout=60)
    except Exception as e:  # noqa: BLE001
        return "", f"DPAPI call failed: {type(e).__name__}"
    if r.returncode != 0 or not r.stdout.strip():
        return "", "DPAPI unprotect failed (rc=%d)" % r.returncode
    return r.stdout.strip(), "DPAPI CurrentUser"


def read_token() -> tuple[str, str]:
    if os.environ.get("VI_TG_TOKEN_FILE"):
        return _file_token(Path(os.environ["VI_TG_TOKEN_FILE"]))
    tok, why = _dpapi_token()
    if tok:
        return tok, why
    tok2, why2 = _file_token(TOKEN_FILE)
    return (tok2, why2) if tok2 else ("", f"{why}; {why2}")


def load_target(path: Path = TARGET) -> dict:
    try:
        t = json.loads(Path(path).read_text())
        return {"chat_id": int(t["chat_id"]), "message_thread_id": int(t["message_thread_id"])}
    except Exception:  # noqa: BLE001
        return {}


def redact(s: str, tok: str) -> str:
    return s.replace(tok, "<token>") if tok else s


def send(text: str, dry: bool = False, target: dict | None = None, timeout: float = 20) -> tuple[bool, str]:
    target = target if target is not None else load_target()
    if not target:
        return False, f"no Telegram target ({TARGET})"
    if dry:
        return True, f"DRY-RUN target=topic {target['message_thread_id']} chars={len(text)}"
    tok, src = read_token()
    if not tok:
        return False, f"no token ({src})"
    base = os.environ.get("VI_TG_API", "https://api.telegram.org")
    body = json.dumps({**target, "text": text[:4000], "disable_web_page_preview": True}).encode()
    req = urllib.request.Request(f"{base}/bot{tok}/sendMessage", body, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            d = json.loads(r.read().decode() or "{}")
        if d.get("ok"):
            return True, f"sent message_id {d['result']['message_id']} (token: {src})"
        return False, redact(f"Telegram not ok: {d.get('description', '?')}", tok)
    except urllib.error.HTTPError as e:
        try:
            desc = json.loads(e.read().decode()).get("description", "")
        except Exception:  # noqa: BLE001
            desc = ""
        return False, redact(f"HTTP {e.code}: {desc}", tok)
    except Exception as e:  # noqa: BLE001
        return False, redact(f"{type(e).__name__}: {e}", tok)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("text", nargs="*")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", action="store_true", help="report token source and target; send nothing")
    a = ap.parse_args(argv)
    if a.check:
        tok, src = read_token()
        t = load_target()
        print(f"token: {'found via ' + src if tok else 'MISSING (' + src + ')'}; target: {('topic ' + str(t['message_thread_id'])) if t else 'MISSING'}")
        return 0 if tok and t else 1
    ok, info = send(" ".join(a.text) or "voice-improve test, no action", dry=a.dry_run)
    print(("OK " if ok else "FAIL ") + info)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
