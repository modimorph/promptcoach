import http.server
import json
import os
import pathlib
import secrets
import threading
import urllib.parse

TOKF = pathlib.Path.home() / ".config/voice-live/token"
HTML = (pathlib.Path(__file__).parent / "panel.html").read_text()


def token():
    if not TOKF.exists():
        TOKF.parent.mkdir(parents=True, exist_ok=True)
        TOKF.write_text(secrets.token_urlsafe(9))
        os.chmod(TOKF, 0o600)
    return TOKF.read_text().strip()


def start(pipe, hosts, port):
    if not hosts:
        return []
    tok = token()

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _ok(self, body, ctype="application/json"):
            b = body.encode() if isinstance(body, str) else body
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def _auth(self):
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            if q.get("k", [""])[0] != tok:
                self.send_response(403)
                self.end_headers()
                return False
            return True

        def do_GET(self):
            if not self._auth():
                return
            path = urllib.parse.urlsplit(self.path).path
            if path == "/":
                self._ok(HTML, "text/html; charset=utf-8")
            elif path == "/state":
                self._ok(json.dumps({"mode": pipe.mixer.mode, "phrases": pipe.stats.recent(),
                                     "summary": pipe.stats.summary(), "backlog_s": round(pipe.mixer.backlog_s(), 2),
                                     "mic_db": round(20 * __import__("math").log10(max(pipe.mixer.in_level, 1e-5)), 1),
                                     "mic_gate_db": round(pipe.mixer.gate_db(), 1) if hasattr(pipe.mixer, "gate_db") else None,
                                     "mic_floor_db": round(getattr(pipe.mixer, "floor_db", 0.0), 1),
                                     "voice_held": bool(getattr(pipe.mixer, "events", None) is not None and not getattr(pipe.mixer, "gate_open", True)),
                                     "input_device": getattr(pipe, "input_name", ""), "input_warning": getattr(pipe, "input_warn", ""),
                                     "models": __import__("hosting").live_state(pipe)}))
            else:
                self.send_response(404)
                self.end_headers()

        def do_POST(self):
            if not self._auth():
                return
            path = urllib.parse.urlsplit(self.path).path
            if path.startswith("/mode/"):
                self._ok(json.dumps({"mode": pipe.mixer.set_mode(path[6:])}))
            else:
                self.send_response(404)
                self.end_headers()

    servers = []
    for h in [x.strip() for x in hosts.split(",") if x.strip()]:
        try:
            s = http.server.ThreadingHTTPServer((h, port), H)
        except OSError as e:
            print(f"[panel] cannot bind {h}:{port}: {e}", flush=True)
            continue
        threading.Thread(target=s.serve_forever, daemon=True).start()
        servers.append(s)
        print(f"[panel] http://{h}:{port}/?k={tok}", flush=True)
    return servers
