import http.client
import json
import pathlib
import time
import urllib.parse

PROMPT = (pathlib.Path(__file__).parent / "prompts" / "live_v1.txt").read_text().strip()


class Rewriter:
    def __init__(self, url="http://100.100.0.10:8085/v1", model="coach", temperature=0.1, timeout_s=1.2, prompt=None):
        self.prompt = prompt or PROMPT
        u = urllib.parse.urlsplit(url.rstrip("/") + "/chat/completions")
        self.host, self.port, self.path = u.hostname, u.port or 80, u.path
        self.model, self.temperature, self.timeout_s = model, temperature, timeout_s
        self.conn = None
        self.last_timings = {}

    def _conn(self):
        if self.conn is None:
            self.conn = http.client.HTTPConnection(self.host, self.port, timeout=self.timeout_s)
        return self.conn

    def rewrite(self, raw, prev=""):
        t0 = time.perf_counter()
        out, ms, err = self._rewrite(raw, prev)
        if out is None and err.startswith(("RemoteDisconnected", "BrokenPipe", "ConnectionReset")) and ms < 150:
            out, _, err = self._rewrite(raw, prev)
            ms = (time.perf_counter() - t0) * 1e3
        return out, ms, err

    def _rewrite(self, raw, prev=""):
        user = (f"Previous phrase: {prev}\n" if prev else "") + f"Phrase: {raw}"
        body = {"model": self.model, "temperature": self.temperature, "max_tokens": max(24, 3 * len(raw.split()) + 8),
                "stream": False, "chat_template_kwargs": {"enable_thinking": False},
                "messages": [{"role": "system", "content": self.prompt}, {"role": "user", "content": user}]}
        t0 = time.perf_counter()
        try:
            c = self._conn()
            c.timeout = self.timeout_s
            c.request("POST", self.path, json.dumps(body), {"Content-Type": "application/json"})
            r = c.getresponse()
            data = r.read()
            if r.status != 200:
                raise RuntimeError(f"HTTP {r.status}")
            j = json.loads(data)
            self.last_timings = j.get("timings") or {}
            txt = j["choices"][0]["message"]["content"].strip()
            for pre in ("Phrase:", "Fixed phrase:", "Output:"):
                if txt.startswith(pre):
                    txt = txt[len(pre):].strip()
            return txt.strip('"').strip(), (time.perf_counter() - t0) * 1e3, ""
        except Exception as e:
            try:
                self.conn.close()
            except Exception:
                pass
            self.conn = None
            return None, (time.perf_counter() - t0) * 1e3, type(e).__name__ + ": " + str(e)[:80]

    def ping(self):
        body = {"model": self.model, "max_tokens": 1, "stream": False, "chat_template_kwargs": {"enable_thinking": False},
                "messages": [{"role": "system", "content": self.prompt}, {"role": "user", "content": "Phrase: ok"}]}
        try:
            c = self._conn()
            c.timeout = min(self.timeout_s, 1.0)
            if c.sock is not None:
                c.sock.settimeout(c.timeout)
            c.request("POST", self.path, json.dumps(body), {"Content-Type": "application/json"})
            c.getresponse().read()
        except Exception:
            self.conn = None

    def warm(self):
        return self.rewrite("Hello everyone.")
