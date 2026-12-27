import io, json, os, pathlib, sys, threading, time, types, urllib.request, importlib.util
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import numpy as np, soundfile as sf
HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import vi_client
PCDIR = pathlib.Path(os.environ.get("VI_PCDIR", str(pathlib.Path.home() / "cluster/voice-live/pc")))


def fresh(tmp):
    vi_client._FLAG = str(tmp / "live.flag")
    c = vi_client._Cap()
    return c, pathlib.Path(vi_client._FLAG)


def touched(flag):
    return flag.exists()


def reset(c, flag):
    c._last_touch = 0.0
    if flag.exists():
        flag.unlink()


def wav():
    b = io.BytesIO(); sf.write(b, np.zeros(16000, np.float32) + 0.1, 16000, format="WAV", subtype="PCM_16"); return b.getvalue()


def test_asr_flag(tmp_path):
    sys.path.insert(0, str(PCDIR)); import asr_server
    c, flag = fresh(tmp_path); c.audio = lambda *a, **k: None
    asr_server.CAP = c
    asr_server.M = types.SimpleNamespace(transcribe=lambda a, language=None, context=None: "t")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), asr_server.H); port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    body = b'--B\r\nContent-Disposition: form-data; name="file"; filename="p.wav"\r\n\r\n' + wav() + b"\r\n--B--\r\n"
    def post(h):
        urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/v1/audio/transcriptions", body,
                               {"Content-Type": "multipart/form-data; boundary=B", **h}), timeout=5).read()
        time.sleep(0.1)
    reset(c, flag); post({"X-VL-Utt": "u-1"}); assert touched(flag), "live ASR request must touch"
    reset(c, flag); post({}); assert touched(flag), "dictation/no-header ASR request is live use too"
    reset(c, flag); post({"X-VL-Src": "eval", "X-VL-Utt": "e-1"}); assert not touched(flag), "eval ASR must not touch"
    srv.shutdown()


def test_rw_flag(tmp_path):
    spec = importlib.util.spec_from_file_location("rwp", str(PCDIR / "rw_proxy.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    class Up(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def log_message(self, *a): pass
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            b = json.dumps({"choices": [{"message": {"content": "x"}}]}).encode()
            self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    up = ThreadingHTTPServer(("127.0.0.1", 0), Up); threading.Thread(target=up.serve_forever, daemon=True).start()
    c, flag = fresh(tmp_path); c.event = lambda *a, **k: None
    m.CAP = c
    px = ThreadingHTTPServer(("127.0.0.1", 0), m.make_handler("127.0.0.1", up.server_address[1])); px.daemon_threads = True
    threading.Thread(target=px.serve_forever, daemon=True).start()
    def post(h):
        urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{px.server_address[1]}/v1/chat/completions",
                               b'{"messages":[]}', {"Content-Type": "application/json", **h}), timeout=5).read()
        time.sleep(0.1)
    reset(c, flag); post({"X-VL-Utt": "u-1"}); assert touched(flag), "live rewrite must touch"
    reset(c, flag); post({}); assert touched(flag), "keep-alive ping (session open) touches"
    reset(c, flag); post({"X-VL-Src": "eval", "X-VL-Utt": "e-1"}); assert not touched(flag), "eval rewrite must not touch"
    px.shutdown(); up.shutdown()


def test_tts_flag(tmp_path):
    try:
        sys.path.insert(0, str(PCDIR)); import vl_tts_server as v
    except ImportError:
        import pytest; pytest.skip("torch/pocket not on this machine; run on the PC")
    c, flag = fresh(tmp_path); c.event = lambda *a, **k: None; c.audio = lambda *a, **k: None
    v.CAP = c
    eng = types.SimpleNamespace(sr=24000)
    def run(src, utt="u-1"):
        ck, dn = v.cap_wrap(eng, utt, "hi", 1, lambda b: None, lambda i: None, src=src)
        ck(b"\0\0"); dn({"first_ms": 1, "gen_ms": 2, "samples": 1}); time.sleep(0.1)
    reset(c, flag); run("live"); assert touched(flag), "live TTS request must touch"
    reset(c, flag); run("live", utt=None); assert touched(flag), "TTS request from an old client (no utt) touches"
    reset(c, flag); run("eval"); assert not touched(flag), "eval TTS must not touch"


if __name__ == "__main__":
    import tempfile
    for t in (test_asr_flag, test_rw_flag, test_tts_flag):
        try:
            t(pathlib.Path(tempfile.mkdtemp())); print("PASS", t.__name__)
        except Exception as e:
            print("FAIL", t.__name__, type(e).__name__, e)
