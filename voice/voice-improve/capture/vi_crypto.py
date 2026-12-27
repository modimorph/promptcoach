import base64
import json
import os
import pathlib

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

MAGIC = b"VI1"
AAD = b"vi-capture-1"
KEY_PATH = pathlib.Path(os.environ.get("VI_KEY", str(pathlib.Path.home() / ".vi" / "capture.key")))


def load_key(path=None, create=False):
    p = pathlib.Path(path or KEY_PATH)
    if not p.exists():
        if not create:
            raise FileNotFoundError("capture key missing")
        p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(os.urandom(32))
    if os.name != "nt" and (p.stat().st_mode & 0o077):
        raise PermissionError("capture key mode must be 600")
    k = p.read_bytes()
    if len(k) != 32:
        raise ValueError("capture key has wrong length")
    return k


class Box:
    def __init__(self, key=None):
        self.k = AESGCM(key if key is not None else load_key())

    def seal(self, data: bytes) -> bytes:
        n = os.urandom(12)
        return MAGIC + n + self.k.encrypt(n, data, AAD)

    def open(self, blob: bytes) -> bytes:
        if blob[:3] != MAGIC:
            raise ValueError("not a VI1 file")
        return self.k.decrypt(blob[3:15], blob[15:], AAD)

    def seal_line(self, obj) -> str:
        n = os.urandom(12)
        return base64.b64encode(n + self.k.encrypt(n, json.dumps(obj, ensure_ascii=False).encode(), AAD)).decode()

    def open_line(self, line: str):
        b = base64.b64decode(line)
        return json.loads(self.k.decrypt(b[:12], b[12:], AAD))

    def write_file(self, path, data: bytes):
        p = pathlib.Path(path)
        p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = p.with_name(p.name + ".tmp")
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(self.seal(data))
        os.replace(tmp, p)

    def read_file(self, path) -> bytes:
        return self.open(pathlib.Path(path).read_bytes())

    def append_jsonl(self, path, obj):
        p = pathlib.Path(path)
        p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, "a") as f:
            f.write(self.seal_line(obj) + "\n")

    def read_jsonl(self, path):
        out = []
        p = pathlib.Path(path)
        if not p.exists():
            return out
        for ln in p.read_text().splitlines():
            if ln.strip():
                out.append(self.open_line(ln))
        return out
