#!/usr/bin/env python3
import argparse
import base64
import collections
import io
import json
import os
import pathlib
import queue
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from vi_crypto import Box, load_key  # noqa: E402

ROOT = pathlib.Path.home() / "vi" / "capture"
MAXQ = 500
HOLD_S = 30.0
HOLD_MAX_UTTS = 400
HOLD_MAX_BYTES = 48 << 20


class Filter:

    def __init__(self, box, root):
        self.box, self.root = box, root
        self.ref = None
        self.thr = None
        self.m = None
        self.err = ""
        self.reload()

    def reload(self):
        try:
            import numpy as np
            self.ref = np.load(io.BytesIO(self.box.read_file(self.root / "keep" / "ecapa_ref.vi")))
            self.thr = float(json.loads((self.root / "keep" / "ecapa_thr.json").read_text())["threshold"])
            self.err = ""
        except Exception as e:
            self.ref, self.thr, self.err = None, None, type(e).__name__

    def _model(self):
        if self.m is None:
            from speechbrain.inference.speaker import EncoderClassifier
            self.m = EncoderClassifier.from_hparams(source="speechbrain/spkrec-ecapa-voxceleb", run_opts={"device": "cpu"})
        return self.m

    def embed(self, a16):
        import torch
        with torch.no_grad():
            return self._model().encode_batch(torch.from_numpy(a16).float()[None]).squeeze().cpu().numpy()

    def score(self, a16):
        if self.ref is None or self.thr is None:
            return None
        import numpy as np
        e = self.embed(a16)
        return float(np.dot(e, self.ref) / (np.linalg.norm(e) * np.linalg.norm(self.ref) + 1e-9))


class Store:
    def __init__(self, root, box, filt=None):
        self.root, self.box, self.filt = pathlib.Path(root), box, filt
        self.q = queue.Queue(maxsize=MAXQ)
        self.dropped_utts = collections.OrderedDict()
        self.verified_utts = collections.OrderedDict()
        self.held = collections.OrderedDict()
        self.held_bytes = 0
        self.counts = collections.Counter()
        self.lock = threading.Lock()
        self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
        os.chmod(self.root, 0o700)
        threading.Thread(target=self._worker, daemon=True).start()

    def private(self):
        return (self.root / "private.flag").exists()

    def day(self):
        return self.root / "raw" / time.strftime("%Y-%m-%d")

    def _count(self, k):
        self.counts[k] += 1
        d = self.day()
        d.mkdir(mode=0o700, parents=True, exist_ok=True)
        f = d / "counts.json"
        try:
            c = json.loads(f.read_text()) if f.exists() else {}
            c[k] = c.get(k, 0) + 1
            f.write_text(json.dumps(c))
        except Exception:
            pass

    def _drop_utt(self, utt):
        self.dropped_utts[utt] = 1
        while len(self.dropped_utts) > 4000:
            self.dropped_utts.popitem(last=False)
        try:
            d = self.day()
            d.mkdir(mode=0o700, parents=True, exist_ok=True)
            with open(d / "dropped_utts.txt", "a") as f:
                f.write(utt + "\n")
        except Exception:
            pass

    def submit(self, kind, rec):
        try:
            self.q.put_nowait((kind, rec))
            return True
        except queue.Full:
            self.counts["queue_full"] += 1
            return False

    def _worker(self):
        while True:
            try:
                kind, rec = self.q.get(timeout=1.0)
            except queue.Empty:
                kind = None
            try:
                if kind is not None:
                    self.handle(kind, rec)
                self.expire()
            except Exception as e:
                self.counts["error_" + type(e).__name__] += 1

    def _release(self, utt, why):
        ent = self.held.pop(utt, None)
        if ent:
            self.held_bytes -= ent[1]
            for _ in ent[2]:
                self._count(why)
        return ent

    def hold(self, kind, rec, utt, now=None):
        now = time.monotonic() if now is None else now
        n = len(str(rec.get("audio_b64") or "")) + len(str(rec.get("text") or "")) + 512
        ent = self.held.get(utt)
        if ent is None:
            ent = self.held[utt] = [now, 0, []]
        ent[1] += n
        ent[2].append((kind, rec))
        self.held_bytes += n
        self._count("held")
        while self.held and (len(self.held) > HOLD_MAX_UTTS or self.held_bytes > HOLD_MAX_BYTES):
            self._release(next(iter(self.held)), "dropped_hold_overflow")

    def expire(self, now=None):
        now = time.monotonic() if now is None else now
        while self.held:
            utt, ent = next(iter(self.held.items()))
            if now - ent[0] < HOLD_S:
                break
            self._release(utt, "dropped_unverified")

    def handle(self, kind, rec):
        utt = re.sub(r"[^A-Za-z0-9_-]", "_", str(rec.get("utt", "")))[:80]
        if "rid" in rec:
            try:
                rec["rid"] = int(rec.get("rid") or 0)
            except (TypeError, ValueError):
                rec["rid"] = 0
        if not utt or kind not in ("asr", "rw", "tts"):
            self._count("bad_record")
            return
        if self.private() or rec.get("private"):
            self._count("dropped_private")
            for u in (list(self.held) if self.private() else [utt]):
                self._release(u, "dropped_private")
            return
        if utt in self.dropped_utts:
            self._count("dropped_nonhim_linked")
            return
        if kind != "asr":
            if rec.get("src") == "stream" or rec.get("engine") == "stream":
                self._count("dropped_stream_text")
                return
            if utt.startswith("anon-"):
                self._count("dropped_unverified")
                return
            if utt not in self.verified_utts:
                self.hold(kind, rec, utt)
                return
        b64 = rec.pop("audio_b64", None)
        out = {k: v for k, v in rec.items() if k != "utt"}
        out["utt"] = utt
        d = self.day()
        if kind == "asr" and b64:
            import numpy as np
            import soundfile as sf
            a, sr = sf.read(io.BytesIO(base64.b64decode(b64)), dtype="float32", always_2d=True)
            a = a.mean(axis=1)
            if sr != 16000:
                from math import gcd
                from scipy.signal import resample_poly
                g = gcd(16000, sr)
                a = resample_poly(a, 16000 // g, sr // g).astype(np.float32)
            sc = self.filt.score(a) if (self.filt and len(a) >= 8000) else None
            if sc is None:
                self._count("dropped_filter_unavailable")
                self._drop_utt(utt)
                self._release(utt, "dropped_nonhim_linked")
                return
            if sc < self.filt.thr:
                self._count("dropped_nonhim")
                self._drop_utt(utt)
                self._release(utt, "dropped_nonhim_linked")
                return
            buf = io.BytesIO()
            sf.write(buf, a, 16000, format="FLAC", subtype="PCM_16")
            self.box.write_file(d / "asr" / f"{utt}.flac.vi", buf.getvalue())
            out["ecapa"] = round(sc, 4)
            out["rms"] = round(float(np.sqrt(np.mean(a ** 2))), 5)
            out["audio_secs"] = round(len(a) / 16000, 2)
        elif kind == "asr":
            self._count("dropped_filter_unavailable")
            self._drop_utt(utt)
            self._release(utt, "dropped_nonhim_linked")
            return
        elif kind == "tts" and b64:
            import numpy as np
            import soundfile as sf
            pcm = np.frombuffer(base64.b64decode(b64), "<i2")
            buf = io.BytesIO()
            sf.write(buf, pcm, int(rec.get("sr") or 24000), format="FLAC", subtype="PCM_16")
            name = f"tts/{utt}.{rec.get('rid', 0)}.flac.vi"
            self.box.write_file(d / name, buf.getvalue())
            out["audio_file"] = name
        self.box.append_jsonl(d / f"{kind}.jsonl.vi", out)
        if kind == "asr":
            self.verified_utts[utt] = 1
            while len(self.verified_utts) > 4000:
                self.verified_utts.popitem(last=False)
        self._count("kept_" + kind)
        if kind == "asr":
            ent = self.held.pop(utt, None)
            if ent:
                self.held_bytes -= ent[1]
                for k, r in ent[2]:
                    self._count("released_" + k)
                    self.handle(k, r)


def make_handler(store):
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def _send(self, code, obj):
            b = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            if self.path == "/health":
                self._send(200, {"ok": True, "queue": store.q.qsize(), "counts": dict(store.counts), "held": len(store.held),
                                 "filter": store.filt.err or "ready" if store.filt else "none", "private": store.private()})
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n)
            try:
                if self.path.startswith("/ingest/"):
                    ok = store.submit(self.path.rsplit("/", 1)[1], json.loads(body))
                    return self._send(200, {"queued": ok})
                if self.path == "/private":
                    f = store.root / "private.flag"
                    if json.loads(body).get("on"):
                        f.touch()
                    elif f.exists():
                        f.unlink()
                    return self._send(200, {"private": f.exists()})
                if self.path == "/reload_filter":
                    store.filt.reload()
                    return self._send(200, {"filter": store.filt.err or "ready"})
                self._send(404, {"error": "not found"})
            except Exception as e:
                self._send(400, {"error": type(e).__name__})
    return H


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18791)
    ap.add_argument("--root", default=str(ROOT))
    a = ap.parse_args()
    root = pathlib.Path(a.root)
    box = Box(load_key(create=True))
    store = Store(root, box, Filter(box, root))
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), make_handler(store))
    srv.daemon_threads = True
    print(f"collector 127.0.0.1:{a.port} root={root} filter={store.filt.err or 'ready'}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
