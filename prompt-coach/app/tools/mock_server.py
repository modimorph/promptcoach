#!/usr/bin/env python3
import json, re, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FIX = {"helo": "hello", "wrold": "world", "r": "are", "u": "you", "teh": "the", "pls": "please", "wnat": "want",
       "dont": "don't", "cant": "can't", "im": "I'm", "wanna": "want to", "alot": "a lot", "thx": "thanks", "recieve": "receive",
       "abt": "about", "thing": "feature", "stuf": "stuff", "wich": "which", "tomorow": "tomorrow"}

def rewrite(t):
    words = [FIX.get(w.lower(), w) for w in t.split()]
    s = " ".join(words)
    s = s[:1].upper() + s[1:]
    return s if s.endswith((".", "?", "!")) else s + "."

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(n) or b"{}")
        if not self.path.endswith("/chat/completions"):
            self.send_response(404); self.end_headers(); return
        user = [m["content"] for m in body.get("messages", []) if m["role"] == "user"][-1]
        self.variation = any("different phrasing" in m["content"] for m in body.get("messages", []) if m["role"] == "system")
        self.seen = {"temperature": body.get("temperature"), "seed": body.get("seed")}
        if "FAIL500" in user:
            self.send_response(500); self.end_headers(); return
        if "SLEEP" in user: time.sleep(3)
        if "HEADERSLEEP" in user: time.sleep(3)
        if body.get("stream") and "NOSTREAM" not in user:
            return self.stream(user)
        out = {"id": "mock-1", "object": "chat.completion", "model": "mock-rewriter-v0", **self.armbody(user),
               "choices": [{"index": 0, "finish_reason": "stop",
                            "message": {"role": "assistant", "content": "<think>x</think>\n" + self.text(user)}}]}
        data = json.dumps(out).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(data)))
        self.armhdr(user)
        self.end_headers(); self.wfile.write(data)

    def text(self, user):
        t = rewrite(user)
        return "Alternatively, " + t[:1].lower() + t[1:] if self.variation else t

    def armhdr(self, user):
        if "ARMHDR" in user:
            self.send_header("X-Coach-Arm", "challenger"); self.send_header("X-Coach-Explore", "true")

    def armbody(self, user):
        return {"arm": "base", "explore": True} if "ARMBODY" in user else {}

    def stream(self, user):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream"); self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.armhdr(user)
        self.end_headers()
        def ev(content=None, finish=None):
            d = {"id": "mock-1", "object": "chat.completion.chunk", "model": "mock-rewriter-v0", **self.armbody(user),
                 "choices": [{"index": 0, "finish_reason": finish, "delta": ({"content": content} if content is not None else {})}]}
            self.wfile.write(b"data: " + json.dumps(d).encode() + b"\n\n"); self.wfile.flush()
        self.wfile.write(b": keep-alive\n\n")
        ev("<think>x</think>\n")
        words = self.text(user).split(" ")
        for i, w in enumerate(words):
            ev(w + (" " if i < len(words) - 1 else ""))
            if "STALL" in user and i == 0: time.sleep(3)
            time.sleep(0.02)
        ev(None, "stop")
        self.wfile.write(b"data: [DONE]\n\n"); self.wfile.flush()
        self.close_connection = True

if __name__ == "__main__":
    port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 0
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    print("PORT", srv.server_address[1], flush=True)
    srv.serve_forever()
