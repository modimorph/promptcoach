import base64
import collections
import json
import os
import queue
import socket
import struct
import threading
import time
import urllib.parse
import urllib.request

import numpy as np

DEFAULT_URL = os.environ.get("VOICE_LIVE_TTS_URL", "ws://100.100.0.10:8098/ws")


class _Chunk:
    __slots__ = ("a",)

    def __init__(self, a):
        self.a = a

    def squeeze(self):
        return self

    def numpy(self):
        return self.a

    def numel(self):
        return len(self.a)


class WSConn:

    def __init__(self, url, timeout):
        u = urllib.parse.urlsplit(url)
        self.sock = socket.create_connection((u.hostname, u.port or 80), timeout=timeout)
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        key = base64.b64encode(os.urandom(16)).decode()
        req = (f"GET {u.path or '/'} HTTP/1.1\r\nHost: {u.hostname}:{u.port or 80}\r\nUpgrade: websocket\r\n"
               f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n")
        self.sock.sendall(req.encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            b = self.sock.recv(4096)
            if not b:
                raise ConnectionError("handshake: closed")
            buf += b
        head, _, self.rest = buf.partition(b"\r\n\r\n")
        if b" 101 " not in head.split(b"\r\n", 1)[0]:
            raise ConnectionError("handshake: " + head.split(b"\r\n", 1)[0].decode(errors="replace"))
        self.wlock = threading.Lock()

    def _recvn(self, n):
        while len(self.rest) < n:
            b = self.sock.recv(65536)
            if not b:
                raise ConnectionError("closed")
            self.rest += b
        out, self.rest = self.rest[:n], self.rest[n:]
        return out

    def send(self, data, opcode=1):
        if isinstance(data, str):
            data = data.encode()
        n = len(data)
        hdr = bytes([0x80 | opcode])
        if n < 126:
            hdr += bytes([0x80 | n])
        elif n < 65536:
            hdr += bytes([0x80 | 126]) + struct.pack(">H", n)
        else:
            hdr += bytes([0x80 | 127]) + struct.pack(">Q", n)
        mask = os.urandom(4)
        body = (np.frombuffer(data, np.uint8) ^ np.resize(np.frombuffer(mask, np.uint8), n)).tobytes() if n else b""
        with self.wlock:
            self.sock.sendall(hdr + mask + body)

    def recv(self):
        parts, op0 = [], None
        while True:
            b0, b1 = self._recvn(2)
            op, fin, n = b0 & 0x0F, b0 & 0x80, b1 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._recvn(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._recvn(8))[0]
            mask = self._recvn(4) if b1 & 0x80 else None
            data = self._recvn(n)
            if mask:
                data = (np.frombuffer(data, np.uint8) ^ np.resize(np.frombuffer(mask, np.uint8), n)).tobytes()
            if op == 9:
                self.send(data, 10)
                continue
            if op == 10:
                continue
            if op == 8:
                raise ConnectionError("server closed")
            if op != 0:
                op0 = op
            parts.append(data)
            if fin:
                return op0, b"".join(parts)

    def close(self):
        try:
            self.send(b"", 8)
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass


class RemoteTTS:
    accepts_cap = True

    def __init__(self, url=DEFAULT_URL, connect_timeout=2.0, first_timeout=1.5, chunk_timeout=1.0, ping_s=5.0, on_event=None):
        self.url = url
        self.http = url.replace("ws://", "http://").rsplit("/ws", 1)[0]
        self.connect_timeout, self.first_timeout, self.chunk_timeout, self.ping_s = connect_timeout, first_timeout, chunk_timeout, ping_s
        self.sample_rate = 24000
        self.on_event = on_event
        self.lock = threading.Lock()
        self.conn = None
        self.waiters = {}
        self.next_id = 1
        self.last_rx = 0.0
        self.last_pong = 0.0
        self.rtt_ms = collections.deque(maxlen=50)
        self.state = "down"
        self.server = {}
        self.log = collections.deque(maxlen=500)
        self.down_until = 0.0
        self.backoff_s = 3.0
        self._stop = threading.Event()
        threading.Thread(target=self._keepalive, daemon=True).start()

    def _ensure(self, force=False):
        with self.lock:
            if self.conn is not None:
                return self.conn
            if not force and time.monotonic() < self.down_until:
                raise ConnectionError("PC TTS down (backing off)")
            try:
                c = WSConn(self.url, self.connect_timeout)
            except Exception:
                self.down_until = time.monotonic() + self.backoff_s
                raise
            c.sock.settimeout(None)
            self.conn = c
            self.last_rx = time.monotonic()
            threading.Thread(target=self._reader, args=(c,), daemon=True).start()
            return c

    def _drop(self, c, why=""):
        with self.lock:
            if self.conn is c:
                self.conn = None
                self.state = "down"
        if c is not None:
            c.close()
        for q in list(self.waiters.values()):
            q.put(("error", why or "connection lost"))

    def _reader(self, c):
        try:
            while True:
                op, data = c.recv()
                self.last_rx = time.monotonic()
                if op == 2:
                    rid = struct.unpack("<I", data[:4])[0]
                    q = self.waiters.get(rid)
                    if q is not None:
                        q.put(("pcm", data[4:]))
                elif op == 1:
                    m = json.loads(data)
                    if m.get("op") == "pong":
                        self.last_pong = time.monotonic()
                        if m.get("t"):
                            self.rtt_ms.append((time.monotonic() - m["t"]) * 1e3)
                        self.server = m.get("health") or self.server
                        self.state = "warm"
                    elif m.get("done"):
                        q = self.waiters.get(m.get("id"))
                        if q is not None:
                            q.put(("done", m))
        except Exception as e:
            self._drop(c, f"{type(e).__name__}: {e}")

    def _keepalive(self):
        while not self._stop.wait(self.ping_s):
            c = self.conn
            if c is None:
                try:
                    self.ping()
                except Exception:
                    pass
                continue
            sent = time.monotonic()
            try:
                c.send(json.dumps({"op": "ping", "t": sent}))
            except Exception as e:
                self._drop(c, f"ping send {type(e).__name__}")
                continue
            if self._stop.wait(3.0):
                return
            if self.last_rx < sent and not self.waiters:
                self._drop(c, "ping timeout")

    def ping(self, timeout=None):
        c = self._ensure(force=True)
        t = time.monotonic()
        before = self.last_pong
        c.send(json.dumps({"op": "ping", "t": t}))
        end = t + (timeout or self.connect_timeout)
        while time.monotonic() < end:
            if self.last_pong > before:
                return (self.last_pong - t) * 1e3
            time.sleep(0.005)
        self._drop(c, "ping timeout")
        raise TimeoutError("TTS server ping timeout")

    def health(self, timeout=1.5):
        with urllib.request.urlopen(self.http + "/health", timeout=timeout) as r:
            return json.loads(r.read())

    def close(self):
        self._stop.set()
        self._drop(self.conn, "closed")

    def get_state_for_audio_prompt(self, path):
        return str(path)

    def generate_audio_stream(self, voice, text, frames_after_eos=None, utt=None, src=None, private=False, **kw):
        cap = {}
        if utt:
            cap = {"utt": str(utt), "src": str(src or "live")}
            if private:
                cap["private"] = True
        for attempt in (1, 2):
            got_any = False
            try:
                for ch in self._stream_once(text, attempt, cap):
                    got_any = True
                    yield ch
                return
            except (ConnectionError, OSError, TimeoutError) as e:
                if got_any or attempt == 2:
                    raise
                self._drop(self.conn, f"retry after {type(e).__name__}")

    def _stream_once(self, text, attempt, cap=None):
        c = self._ensure()
        with self.lock:
            rid = self.next_id
            self.next_id += 1
        q = queue.Queue()
        self.waiters[rid] = q
        ev = {"id": rid, "text": text, "attempt": attempt, "t_send": time.monotonic(), "t_first": None, "t_done": None,
              "samples": 0, "error": ""}
        finished = False
        try:
            c.send(json.dumps({"id": rid, "text": text, **(cap or {})}))
            while True:
                try:
                    kind, val = q.get(timeout=self.first_timeout if ev["t_first"] is None else self.chunk_timeout)
                except queue.Empty:
                    raise TimeoutError("no TTS audio in time")
                if kind == "pcm":
                    a = np.frombuffer(val, "<i2").astype(np.float32) / 32767.0
                    if ev["t_first"] is None:
                        ev["t_first"] = time.monotonic()
                    ev["samples"] += len(a)
                    yield _Chunk(a)
                elif kind == "done":
                    ev["server_first_ms"] = val.get("first_ms")
                    ev["server_gen_ms"] = val.get("gen_ms")
                    if val.get("error"):
                        ev["error"] = val["error"]
                    finished = True
                    self.state = "warm"
                    return
                else:
                    raise ConnectionError(val)
        except Exception as e:
            ev["error"] = ev["error"] or f"{type(e).__name__}: {str(e)[:80]}"
            raise
        finally:
            self.waiters.pop(rid, None)
            if not finished and not ev["error"]:
                ev["error"] = "cancelled"
            if not finished:
                try:
                    c.send(json.dumps({"op": "cancel", "id": rid}))
                except Exception:
                    pass
            ev["t_done"] = time.monotonic()
            if ev["t_first"] is not None:
                ev["first_ms"] = round((ev["t_first"] - ev["t_send"]) * 1e3, 1)
            self.log.append(ev)
            if self.on_event:
                try:
                    self.on_event(ev)
                except Exception:
                    pass
