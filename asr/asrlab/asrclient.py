import json
import os
import re
import subprocess
import tempfile
import time
import urllib.request
import uuid
from pathlib import Path

URL = os.environ.get("ASR_URL", "http://100.100.0.10:8790/v1/audio/transcriptions")
INIT_LUA = Path.home() / ".hammerspoon/init.lua"
FFMPEG = next((p for p in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/usr/bin/ffmpeg") if os.path.exists(p)), "ffmpeg")
CONTEXT_FIELD = os.environ.get("ASR_CONTEXT_FIELD", "context")


def live_model() -> str:
    try:
        m = re.search(r'local\s+STT_MODEL\s*=\s*"([^"]+)"', INIT_LUA.read_text())
        if m:
            return m.group(1)
    except OSError:
        pass
    return "mlx-community/Qwen3-ASR-1.7B-8bit"


def hs_state() -> str | None:
    try:
        r = subprocess.run(["hs", "-c", "return hs.console.getConsole()"], capture_output=True, text=True, timeout=8)
    except (OSError, subprocess.TimeoutExpired):
        return None
    st = None
    for m in re.finditer(r"dict: \S+ -> (\w+)", r.stdout):
        st = m.group(1)
    return st


def wait_idle(max_wait: float = 600, poll: float = 5) -> bool:
    t0 = time.time()
    while time.time() - t0 < max_wait:
        if hs_state() in (None, "idle"):
            return True
        time.sleep(poll)
    return False


def to_wav16k(src: Path, dst: Path) -> Path:
    subprocess.run([FFMPEG, "-nostdin", "-loglevel", "error", "-y", "-i", str(src), "-ac", "1", "-ar", "16000", str(dst)],
                   check=True, timeout=60)
    return dst


def _multipart(fields: dict, file_path: Path) -> tuple[bytes, str]:
    b = uuid.uuid4().hex
    parts = []
    for k, v in fields.items():
        if v is None:
            continue
        parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    parts.append(f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="a.wav"\r\n'
                 f'Content-Type: audio/wav\r\n\r\n'.encode() + file_path.read_bytes() + b"\r\n")
    parts.append(f"--{b}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={b}"


def transcribe(audio: Path, model: str | None = None, language: str | None = None, context: str | None = None,
               timeout: float = 180, extra: dict | None = None) -> dict:
    with tempfile.TemporaryDirectory() as td:
        wav = audio if audio.suffix == ".wav" else to_wav16k(audio, Path(td) / "a.wav")
        fields = {"model": model or live_model(), "language": language}
        if context:
            fields[CONTEXT_FIELD] = context
        fields.update(extra or {})
        body, ctype = _multipart(fields, wav)
        req = urllib.request.Request(URL, data=body, headers={"Content-Type": ctype}, method="POST")
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            d = json.loads(resp.read().decode())
        return {"text": (d.get("text") or "").strip(), "secs": round(time.time() - t0, 3)}
