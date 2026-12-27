#!/usr/bin/env python3
import hashlib
import http.client
import http.server
import json
import socket
import sys
import time

try:
    sys.path.append(r"C:\cluster\voice-improve\capture")
    from vi_client import CAP, is_eval
except Exception:                       # pragma: no cover
    class _NoCap:
        def event(self, *a, **k): pass
        def touch_live(self): pass
    CAP = _NoCap()

    def is_eval(src): return str(src or '').lower() == 'eval'

IDLE_S = 600


def make_handler(th, tp):
    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = IDLE_S

        def log_message(self, *a):
            pass

        def setup(self):
            super().setup()
            self.connection.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            self.up = None

        def _upstream(self):
            if self.up is None:
                self.up = http.client.HTTPConnection(th, tp, timeout=120)
            return self.up

        def _proxy(self, method):
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n) if n else None
            hdrs = {k: v for k, v in self.headers.items() if k.lower() in ("content-type", "authorization", "accept")}
            ev = is_eval(self.headers.get("X-VL-Src"))
            if method == "POST" and not ev:
                try:
                    CAP.touch_live()
                except Exception:
                    pass
            utt = self.headers.get("X-VL-Utt") if (method == "POST" and not ev) else None
            t_req = time.perf_counter()
            keep = bytearray()
            for attempt in (1, 2):
                try:
                    up = self._upstream()
                    up.request(method, self.path, body, hdrs)
                    r = up.getresponse()
                    break
                except (http.client.RemoteDisconnected, ConnectionError, BrokenPipeError, OSError):
                    if self.up is not None:
                        self.up.close()
                    self.up = None
                    if attempt == 2:
                        self.send_error(502, "upstream down")
                        return
            self.send_response(r.status)
            for k, v in r.getheaders():
                if k.lower() not in ("connection", "transfer-encoding", "content-length", "keep-alive"):
                    self.send_header(k, v)
            self.send_header("Transfer-Encoding", "chunked")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            while True:
                b = r.read1(65536)
                if not b:
                    break
                self.wfile.write(b"%x\r\n%s\r\n" % (len(b), b))
                self.wfile.flush()
                if utt and len(keep) < 262144:
                    keep += b
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
            if utt:
                self._capture(utt, body, bytes(keep), r.status, (time.perf_counter() - t_req) * 1e3)
            if r.will_close:
                self.up.close()
                self.up = None

        def _capture(self, utt, body, resp, status, ms):
            try:
                req = json.loads(body or b"{}")
                msgs = req.get("messages") or []
                sysm = next((m.get("content", "") for m in msgs if m.get("role") == "system"), "")
                usr = next((m.get("content", "") for m in reversed(msgs) if m.get("role") == "user"), "")
                out, model, tim = "", req.get("model"), {}
                try:
                    j = json.loads(resp)
                    out = j["choices"][0]["message"]["content"]
                    model = j.get("model") or model
                    tim = j.get("timings") or {}
                except Exception:
                    pass
                CAP.event("rw", utt, input=usr, output=out, prompt_sha=hashlib.sha256(sysm.encode()).hexdigest()[:12],
                          model=model, status=status, ms=round(ms), server_ms=round((tim.get("prompt_ms") or 0) + (tim.get("predicted_ms") or 0)),
                          tokens=tim.get("predicted_n"), max_tokens=req.get("max_tokens"), src=self.headers.get("X-VL-Src", "live"),
                          private=self.headers.get("X-VL-Private") == "1")
            except Exception:
                pass

        def do_POST(self):
            self._proxy("POST")

        def do_GET(self):
            self._proxy("GET")

    return H


if __name__ == "__main__":
    (lh, lp), (th, tp) = (x.rsplit(":", 1) for x in sys.argv[1:3])
    srv = http.server.ThreadingHTTPServer((lh, int(lp)), make_handler(th, int(tp)))
    srv.daemon_threads = True
    print(f"rw_proxy {lh}:{lp} -> {th}:{tp}", flush=True)
    srv.serve_forever()
