#!/usr/bin/env python3
import argparse, io, json, sys, threading, time
from email.parser import BytesParser
from email.policy import HTTP
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, "/mnt/c/cluster/prompt-coach/asr")
try:
    sys.path.append("/mnt/c/cluster/voice-improve/capture")
    from vi_client import CAP, is_eval
except Exception:                       # pragma: no cover
    class _NoCap:
        def audio(self, *a, **k): pass
        def event(self, *a, **k): pass
        def touch_live(self): pass
    CAP = _NoCap()

    def is_eval(src): return str(src or '').lower() == 'eval'
LOCK = threading.Lock()
M = None


def load_audio(raw):
    import numpy as np, soundfile as sf
    a, sr = sf.read(io.BytesIO(raw), dtype="float32", always_2d=True)
    a = a.mean(axis=1)
    if sr != 16000:
        import librosa
        a = librosa.resample(a, orig_sr=sr, target_sr=16000)
    return np.ascontiguousarray(a, dtype=np.float32)


def parse_multipart(ctype, body):
    msg = BytesParser(policy=HTTP).parsebytes(b"Content-Type: " + ctype.encode() + b"\r\n\r\n" + body)
    out = {}
    for p in msg.iter_parts():
        n = p.get_param("name", header="content-disposition")
        out[n] = p.get_payload(decode=True)
    return out


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        if self.path.rstrip("/") in ("/v1/models", "/health"):
            self._send(200, {"data": [{"id": "Qwen3-ASR-1.7B"}], "ok": True})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(n)
        if not self.path.startswith("/v1/audio/transcriptions"):
            return self._send(404, {"error": "not found"})
        try:
            f = parse_multipart(self.headers["Content-Type"], body)
            lang = (f.get("language") or b"").decode() or "English"
            ctx = (f.get("context") or b"").decode() or None
            t0 = time.time()
            a = load_audio(f["file"])
            with LOCK:
                txt = M.transcribe(a, language=lang, context=ctx) if len(a) > 800 else ""
            self._send(200, {"text": txt, "secs": round(time.time() - t0, 3)})
            try:
                ev = is_eval(self.headers.get("X-VL-Src"))
                if not ev:
                    CAP.touch_live()
                utt = self.headers.get("X-VL-Utt")
                if utt and not ev:
                    CAP.audio("asr", utt, f["file"], text=txt, context=ctx, language=lang, model="Qwen3-ASR-1.7B",
                              ms=round((time.time() - t0) * 1e3), src=self.headers.get("X-VL-Src", "live"),
                              private=self.headers.get("X-VL-Private") == "1")
            except Exception:
                pass
        except Exception as e:
            self._send(500, {"error": repr(e)})


def main():
    global M
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.1"); ap.add_argument("--port", type=int, default=18790)
    ap.add_argument("--keepwarm-s", type=int, default=120)
    a = ap.parse_args()
    from asrlab.hfasr import HFASR
    import numpy as np
    M = HFASR()
    import torch
    dt = next(M.model.parameters()).dtype

    def tr(wav, language="English", context=None, max_new_tokens=512):
        enc = M.prompt_inputs(wav, language, context)
        enc = {k: (v.to(M.device, dtype=dt) if hasattr(v, "is_floating_point") and v.is_floating_point() else v.to(M.device) if hasattr(v, "to") else v) for k, v in enc.items()}
        with torch.no_grad():
            gen = M.model.generate(**enc, max_new_tokens=max_new_tokens, do_sample=False)
        txt = M.proc.tokenizer.batch_decode(gen[:, enc["input_ids"].shape[1]:], skip_special_tokens=True)[0]
        return (txt.split("<asr_text>", 1)[1] if "<asr_text>" in txt else txt).strip()
    M.transcribe = tr
    sil = np.zeros(16000, dtype=np.float32) + 1e-4 * np.random.randn(16000).astype(np.float32)
    for _ in range(3):
        M.transcribe(sil)
    print("warm", flush=True)

    def keep():
        while True:
            time.sleep(a.keepwarm_s)
            if LOCK.acquire(blocking=False):
                try: M.transcribe(sil)
                finally: LOCK.release()
    threading.Thread(target=keep, daemon=True).start()
    ThreadingHTTPServer((a.host, a.port), H).serve_forever()


if __name__ == "__main__":
    main()
