import base64
import hashlib
import json
import pathlib
import socket
import struct
import sys
import threading
import time

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "live"))
import tts_remote  # noqa: E402

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


def _frame(op, data):
    n = len(data)
    h = bytes([0x80 | op]) + (bytes([n]) if n < 126 else bytes([126]) + struct.pack(">H", n) if n < 65536 else bytes([127]) + struct.pack(">Q", n))
    return h + data


class FakeServer:

    def __init__(self, mode="ok", chunks=3):
        self.mode, self.chunks = mode, chunks
        self.srv = socket.socket()
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(4)
        self.port = self.srv.getsockname()[1]
        self.got = []
        self.conns = []
        threading.Thread(target=self._accept, daemon=True).start()

    def url(self):
        return f"ws://127.0.0.1:{self.port}/ws"

    def _accept(self):
        while True:
            try:
                c, _ = self.srv.accept()
            except OSError:
                return
            self.conns.append(c)
            threading.Thread(target=self._serve, args=(c,), daemon=True).start()

    def _serve(self, c):
        req = b""
        while b"\r\n\r\n" not in req:
            req += c.recv(4096)
        key = [l.split(b": ")[1] for l in req.split(b"\r\n") if l.lower().startswith(b"sec-websocket-key")][0].decode()
        acc = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
        c.sendall(f"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {acc}\r\n\r\n".encode())
        buf = b""
        try:
            while True:
                while len(buf) < 2:
                    buf += c.recv(65536)
                n = buf[1] & 0x7F
                off = 2
                if n == 126:
                    n, off = struct.unpack(">H", buf[2:4])[0], 4
                while len(buf) < off + 4 + n:
                    buf += c.recv(65536)
                mask, data, buf = buf[off:off + 4], buf[off + 4:off + 4 + n], buf[off + 4 + n:]
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
                if not data:
                    continue
                m = json.loads(data)
                self.got.append(m)
                if m.get("op") == "ping":
                    c.sendall(_frame(1, json.dumps({"op": "pong", "t": m["t"], "health": {"ok": True}}).encode()))
                elif "text" in m and self.mode == "ok":
                    for _ in range(self.chunks):
                        c.sendall(_frame(2, struct.pack("<I", m["id"]) + (np.ones(1920, "<i2") * 1000).tobytes()))
                    c.sendall(_frame(1, json.dumps({"id": m["id"], "done": True, "first_ms": 30.0, "gen_ms": 90.0}).encode()))
        except Exception:
            pass

    def kill_conns(self):
        for c in self.conns:
            try:
                c.shutdown(socket.SHUT_RDWR)
                c.close()
            except OSError:
                pass


def test_stream_and_telemetry():
    s = FakeServer()
    ev = []
    t = tts_remote.RemoteTTS(url=s.url(), on_event=ev.append, ping_s=60)
    chunks = [c.squeeze().numpy() for c in t.generate_audio_stream(None, "Hello there.")]
    assert len(chunks) == 3 and all(c.dtype == np.float32 and len(c) == 1920 for c in chunks)
    assert abs(chunks[0][0] - 1000 / 32767) < 1e-6
    assert ev and ev[-1]["server_first_ms"] == 30.0 and ev[-1]["first_ms"] is not None and ev[-1]["error"] == ""
    assert t.ping() > 0 and t.state == "warm"


def test_cancel_on_early_stop():
    s = FakeServer(chunks=5)
    t = tts_remote.RemoteTTS(url=s.url(), ping_s=60)
    g = t.generate_audio_stream(None, "A long sentence.")
    next(g)
    g.close()
    time.sleep(0.2)
    assert any(m.get("op") == "cancel" for m in s.got)


def test_reconnect_after_server_drop():
    s = FakeServer()
    t = tts_remote.RemoteTTS(url=s.url(), ping_s=60)
    assert len(list(t.generate_audio_stream(None, "one"))) == 3
    s.kill_conns()
    time.sleep(0.2)
    assert len(list(t.generate_audio_stream(None, "two"))) == 3


def test_silent_server_times_out_bounded():
    s = FakeServer(mode="silent")
    t = tts_remote.RemoteTTS(url=s.url(), first_timeout=0.3, ping_s=60)
    t0 = time.monotonic()
    try:
        list(t.generate_audio_stream(None, "x"))
        raise AssertionError("expected TimeoutError")
    except TimeoutError:
        pass
    assert time.monotonic() - t0 < 1.5


def test_down_server_fails_fast_then_backs_off():
    sk = socket.socket()
    sk.bind(("127.0.0.1", 0))
    port = sk.getsockname()[1]
    sk.close()
    t = tts_remote.RemoteTTS(url=f"ws://127.0.0.1:{port}/ws", connect_timeout=0.5, ping_s=60)
    for _ in range(2):
        t0 = time.monotonic()
        try:
            list(t.generate_audio_stream(None, "x"))
        except OSError:
            pass
        assert time.monotonic() - t0 < 1.2
