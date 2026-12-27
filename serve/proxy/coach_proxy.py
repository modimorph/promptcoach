#!/usr/bin/env python3
import argparse
import json
import os
import random
import sys
import threading
import time
import http.client
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOP = {"connection", "keep-alive", "transfer-encoding", "content-length", "proxy-connection", "upgrade", "te", "trailer"}


class Arms:
    def __init__(self, path, seed=None):
        self.path, self.mtime, self.cfg = path, None, {}
        self.rng = random.Random(seed)
        self.lock = threading.Lock()

    def load(self):
        try:
            m = os.path.getmtime(self.path)
            if m != self.mtime:
                with open(self.path) as f:
                    self.cfg = json.load(f)
                self.mtime = m
        except (OSError, ValueError) as e:
            print(f"arms file: {e}", file=sys.stderr)
        return self.cfg

    def upstream(self, default):
        with self.lock:
            return str(self.load().get("upstream") or default)

    def pick(self):
        with self.lock:
            c = self.load()
            ch = c.get("challenger")
            explore = bool(ch) and self.rng.random() < float(c.get("explore_rate", 0.0))
            arm = ch if explore else c.get("champion") or {"name": "champion", "lora": None}
            return arm, explore


class Pool:
    def __init__(self):
        self.idle, self.lock = {}, threading.Lock()

    def get(self, base):
        u = urllib.parse.urlsplit(base)
        key = (u.hostname, u.port or 80)
        with self.lock:
            lst = self.idle.get(key) or []
            if lst:
                return key, lst.pop(), True
        return key, http.client.HTTPConnection(key[0], key[1], timeout=600), False

    def put(self, key, conn):
        with self.lock:
            lst = self.idle.setdefault(key, [])
            if len(lst) < 8:
                lst.append(conn)
                return
        conn.close()


class Slots:
    WARM = {"model": "coach", "max_tokens": 8, "temperature": 0.2, "stream": False, "chat_template_kwargs": {"enable_thinking": False},
            "messages": [{"role": "system", "content": "Rewrite the user's text as a clearer, tighter prompt. Keep the meaning. Keep the language. Output only the rewrite."},
                         {"role": "user", "content": "pls fix the bug in my login page its broken"}]}

    CONNECT_TIMEOUT = 0.4

    def __init__(self, urls, interval=2.0, standby_off=None, warm=True):
        self.urls, self.interval, self.standby_off, self.do_warm = list(urls), interval, standby_off, warm
        self.state = {u: {"up": False, "since": None, "warm": False, "err": None, "checked": None} for u in self.urls}
        self.failovers, self.last_failover = 0, None
        self.lock = threading.Lock()

    def other(self, active):
        for u in self.urls:
            if u != active:
                return u
        return None

    def is_up(self, url):
        with self.lock:
            return bool((self.state.get(url) or {}).get("up"))

    def standby_for(self, active):
        if self.standby_off and os.path.exists(self.standby_off):
            return None
        return self.other(active) if active in self.urls else None

    def mark_down(self, url):
        with self.lock:
            if url in self.state:
                self.state[url]["up"] = False

    def note_failover(self):
        with self.lock:
            self.failovers += 1
            self.last_failover = time.time()

    def _check(self, u):
        up, err = False, None
        try:
            c = http.client.HTTPConnection(*self._hp(u), timeout=self.CONNECT_TIMEOUT)
            c.connect(); c.sock.settimeout(1.0)
            c.request("GET", "/health"); r = c.getresponse(); r.read(); c.close()
            up = r.status == 200
            err = None if up else f"status {r.status}"
        except Exception as e:                          # noqa: BLE001
            err = repr(e)[:80]
        with self.lock:
            st = self.state[u]
            was = st["up"]
            st.update(up=up, err=err, checked=time.time())
            if up and not was:
                st.update(since=time.time(), warm=False)
            if not up:
                st["warm"] = False
            need_warm = up and not st["warm"] and self.do_warm and not st.get("warming")
            if need_warm:
                st["warming"] = True
        if need_warm:
            threading.Thread(target=self._warm, args=(u,), daemon=True).start()

    def check_once(self):
        ts = [threading.Thread(target=self._check, args=(u,)) for u in self.urls]
        for t in ts:
            t.start()
        for t in ts:
            t.join()

    def _hp(self, u):
        x = urllib.parse.urlsplit(u)
        return x.hostname, x.port or 80

    def _warm(self, u):
        ok = False
        try:
            c = http.client.HTTPConnection(*self._hp(u), timeout=20)
            c.request("POST", "/v1/chat/completions", json.dumps(self.WARM), {"Content-Type": "application/json"})
            r = c.getresponse(); r.read(); c.close(); ok = r.status == 200
        except Exception:                               # noqa: BLE001
            pass
        with self.lock:
            self.state[u]["warm"] = ok
            self.state[u]["warming"] = False

    def start(self):
        def loop():
            while True:
                try:
                    self.check_once()
                except Exception as e:                  # noqa: BLE001
                    print(f"health loop: {e!r}", file=sys.stderr)
                time.sleep(self.interval)
        threading.Thread(target=loop, daemon=True).start()
        return self

    def snapshot(self, active):
        with self.lock:
            sb = self.other(active) if active in self.urls else None
            def row(u):
                st = self.state.get(u) or {}
                return {"url": u, "up": bool(st.get("up")), "warm": bool(st.get("warm")), "since": st.get("since"), "error": st.get("err")}
            a = row(active)
            b = row(sb) if sb else None
            off = bool(self.standby_off and os.path.exists(self.standby_off))
            return {"active": a, "standby": b, "standby_off": off, "failovers": self.failovers, "last_failover": self.last_failover,
                    "checked": max([self.state[u]["checked"] or 0 for u in self.urls] or [0]) or None}


STALE = (http.client.RemoteDisconnected, http.client.BadStatusLine, ConnectionResetError, ConnectionAbortedError, BrokenPipeError)


def make_handler(upstream, arms, pool=None, slots=None, first_byte=8.0):
    pool = pool or Pool()

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        disable_nagle_algorithm = True

        def log_message(self, *a):
            pass

        def _hdrs(self, body):
            hdrs = {k: v for k, v in self.headers.items() if k.lower() not in HOP and k.lower() != "host"}
            if body is not None:
                hdrs["Content-Length"] = str(len(body))
            return hdrs

        def _try_once(self, base, method, body, hdrs, timeout):
            err = None
            for _ in range(2):
                key, conn, reused = pool.get(base)
                try:
                    if conn.sock is None:
                        conn.timeout = min(timeout, Slots.CONNECT_TIMEOUT)
                        conn.connect()
                    conn.sock.settimeout(timeout)
                    conn.request(method, self.path, body=body, headers=hdrs)
                    r = conn.getresponse()
                    if conn.sock is not None:
                        conn.sock.settimeout(600)
                    return key, conn, r
                except STALE as e:
                    conn.close(); err = e
                    if reused:
                        continue
                    break
                except Exception as e:                  # noqa: BLE001
                    conn.close(); err = e
                    break
            raise err

        def _upstream_response(self, method, body):
            hdrs = self._hdrs(body)
            self.failed_over = False
            active = arms.upstream(upstream)
            sb = slots.standby_for(active) if slots else None
            if sb and (slots.is_up(sb) or not slots.is_up(active)):
                order = [active, sb] if slots.is_up(active) else [sb, active]
                err = None
                if order[0] != active:
                    slots.note_failover(); self.failed_over = True
                for i, base in enumerate(order):
                    try:
                        key, conn, r = self._try_once(base, method, body, hdrs, first_byte)
                    except Exception as e:              # noqa: BLE001
                        err = e
                        slots.mark_down(base)
                        if i == 0 and len(order) > 1:
                            slots.note_failover(); self.failed_over = True
                        continue
                    if r.status >= 500 and i < len(order) - 1:
                        err = RuntimeError(f"{base} answered {r.status}")
                        r.read(); conn.close()
                        slots.note_failover(); self.failed_over = True
                        continue
                    return key, conn, r
                raise err
            err = None
            for attempt in range(5):
                key, conn, reused = pool.get(arms.upstream(upstream))
                try:
                    conn.request(method, self.path, body=body, headers=hdrs)
                    return key, conn, conn.getresponse()
                except STALE as e:
                    conn.close(); err = e
                    if reused:
                        continue
                    if attempt >= 3:
                        break
                    time.sleep(0.4)
                except ConnectionRefusedError as e:
                    conn.close(); err = e
                    if attempt >= 3:
                        break
                    time.sleep(0.4)
                except Exception as e:                  # noqa: BLE001
                    conn.close(); err = e
                    break
            raise err

        def _forward(self, method, body=None, arm=None, explore=None):
            try:
                key, conn, r = self._upstream_response(method, body)
            except Exception as e:
                msg = json.dumps({"error": f"proxy: upstream unreachable: {e!r}"}).encode()
                self.send_response(502); self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(msg))); self.end_headers(); self.wfile.write(msg)
                return
            self.send_response(r.status)
            for k, v in r.headers.items():
                if k.lower() not in HOP:
                    self.send_header(k, v)
            if getattr(self, "failed_over", False):
                self.send_header("X-Coach-Failover", "true")
            if arm is not None:
                self.send_header("X-Coach-Arm", arm.get("name", "champion"))
                self.send_header("X-Coach-Explore", "true" if explore else "false")
            length = r.getheader("Content-Length")
            no_body = method == "HEAD" or r.status in (204, 304) or 100 <= r.status < 200
            chunked = length is None and not no_body
            if length is not None:
                self.send_header("Content-Length", length)
            elif chunked:
                self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            ok = False
            try:
                while not no_body:
                    chunk = r.read1(65536)
                    if not chunk:
                        break
                    self.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk) if chunked else chunk)
                if chunked:
                    self.wfile.write(b"0\r\n\r\n")
                ok = True
            finally:
                if ok and not r.will_close:
                    r.close(); pool.put(key, conn)
                else:
                    conn.close()
                if not ok:
                    self.close_connection = True

        def do_GET(self):
            if slots is not None and self.path.split("?")[0] == "/health":
                snap = slots.snapshot(arms.upstream(upstream))
                up = snap["active"]["up"] or bool(snap["standby"] and snap["standby"]["up"])
                snap["status"] = "ok" if up else "error"
                snap["mode"] = "active" if snap["active"]["up"] else ("failover-to-standby" if up else "down")
                msg = json.dumps(snap).encode()
                self.send_response(200 if up else 503); self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(msg))); self.end_headers(); self.wfile.write(msg)
                return
            self._forward("GET")

        def do_POST(self):
            raw = self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))
            if not self.path.rstrip("/").endswith("/chat/completions"):
                return self._forward("POST", raw)
            try:
                body = json.loads(raw or b"{}")
            except ValueError:
                return self._forward("POST", raw)
            arm, explore = arms.pick()
            if arm.get("lora") is not None:
                body["lora"] = arm["lora"]
            self._forward("POST", json.dumps(body).encode(), arm, explore)
    return H


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--listen", default="0.0.0.0:8084")
    ap.add_argument("--upstream", default="http://127.0.0.1:8083")
    ap.add_argument("--arms", required=True)
    ap.add_argument("--seed", type=int)
    ap.add_argument("--slots", default="", help="comma list of the two slot URLs (enables failover + /health states)")
    ap.add_argument("--standby-off-file", default="", help="when this file exists the standby is not used (training window)")
    ap.add_argument("--health-interval", type=float, default=2.0)
    ap.add_argument("--first-byte", type=float, default=8.0, help="seconds to wait for the first byte before failover")
    a = ap.parse_args(argv)
    host, port = a.listen.rsplit(":", 1)
    slots = Slots([u for u in a.slots.split(",") if u], a.health_interval, a.standby_off_file or None).start() if a.slots else None
    srv = ThreadingHTTPServer((host, int(port)), make_handler(a.upstream, Arms(a.arms, a.seed), slots=slots, first_byte=a.first_byte))
    print(f"PORT {srv.server_port}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
