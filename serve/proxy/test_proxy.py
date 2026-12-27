import json
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import coach_proxy as CP  # noqa: E402


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


@pytest.fixture
def mock():
    port = free_port()
    p = subprocess.Popen([sys.executable, str(HERE.parent / "tests" / "sse_mock.py"), str(port)])
    for _ in range(50):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1)
            break
        except Exception:
            time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    p.kill()


def start(upstream, arms_path, seed=1):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), CP.make_handler(upstream, CP.Arms(str(arms_path), seed)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_port}", srv


def chat(url):
    req = urllib.request.Request(url + "/v1/chat/completions", json.dumps({"stream": True, "messages": [{"role": "user", "content": "x"}]}).encode(),
                                 {"Content-Type": "application/json"})
    r = urllib.request.urlopen(req, timeout=10)
    body = r.read().decode()
    last = [json.loads(l[6:]) for l in body.splitlines() if l.startswith("data: {")][-1]
    return r.headers, body, last


CH = {"name": "champion", "lora": [{"id": 0, "scale": 1.0}, {"id": 1, "scale": 0.0}]}
CL = {"name": "challenger", "lora": [{"id": 0, "scale": 0.0}, {"id": 1, "scale": 1.0}]}


def test_champion_headers_and_lora(mock, tmp_path):
    arms = tmp_path / "arms.json"
    arms.write_text(json.dumps({"explore_rate": 0.0, "champion": CH, "challenger": CL}))
    url, srv = start(mock, arms)
    h, body, last = chat(url)
    assert h["X-Coach-Arm"] == "champion" and h["X-Coach-Explore"] == "false"
    assert last["lora"] == CH["lora"] and "data: [DONE]" in body and "faster." in body
    srv.shutdown()


def test_explore_challenger_and_hot_reload(mock, tmp_path):
    arms = tmp_path / "arms.json"
    arms.write_text(json.dumps({"explore_rate": 1.0, "champion": CH, "challenger": CL}))
    url, srv = start(mock, arms)
    h, _, last = chat(url)
    assert h["X-Coach-Arm"] == "challenger" and h["X-Coach-Explore"] == "true" and last["lora"] == CL["lora"]
    time.sleep(0.01)
    arms.write_text(json.dumps({"explore_rate": 1.0, "champion": {"name": "base", "lora": None}, "challenger": None}))
    import os
    os.utime(arms, (time.time() + 5, time.time() + 5))
    h2, _, last2 = chat(url)
    assert h2["X-Coach-Arm"] == "base" and h2["X-Coach-Explore"] == "false" and last2["lora"] is None
    srv.shutdown()


def test_explore_rate_is_respected(tmp_path):
    arms = tmp_path / "arms.json"
    arms.write_text(json.dumps({"explore_rate": 0.2, "champion": CH, "challenger": CL}))
    a = CP.Arms(str(arms), seed=3)
    n = sum(a.pick()[1] for _ in range(2000))
    assert 330 < n < 470


def test_passthrough_and_upstream_down(mock, tmp_path):
    arms = tmp_path / "arms.json"
    arms.write_text(json.dumps({"champion": CH}))
    url, srv = start(mock, arms)
    r = urllib.request.urlopen(url + "/health", timeout=5)
    assert json.loads(r.read())["status"] == "ok" and r.headers.get("X-Coach-Arm") is None
    srv.shutdown()
    url2, srv2 = start(f"http://127.0.0.1:{free_port()}", arms)
    with pytest.raises(urllib.error.HTTPError) as e:
        chat(url2)
    assert e.value.code == 502 and e.value.headers.get("X-Coach-Arm") is None
    srv2.shutdown()


def test_upstream_flip_in_arms_file(tmp_path):
    import json, threading, urllib.request
    from http.server import BaseHTTPRequestHandler, HTTPServer
    import coach_proxy as cp

    def srv(tag):
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                b = tag.encode(); self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        s = HTTPServer(("127.0.0.1", 0), H); threading.Thread(target=s.serve_forever, daemon=True).start(); return s
    a, b = srv("A"), srv("B")
    arms = tmp_path / "arms.json"
    arms.write_text(json.dumps({"upstream": f"http://127.0.0.1:{a.server_port}"}))
    px = cp.ThreadingHTTPServer(("127.0.0.1", 0), cp.make_handler("http://127.0.0.1:1", cp.Arms(str(arms))))
    threading.Thread(target=px.serve_forever, daemon=True).start()
    get = lambda: urllib.request.urlopen(f"http://127.0.0.1:{px.server_port}/x", timeout=5).read().decode()
    assert get() == "A"
    import os, time
    arms.write_text(json.dumps({"upstream": f"http://127.0.0.1:{b.server_port}"})); os.utime(arms, (time.time() + 5, time.time() + 5))
    assert get() == "B"


def test_client_keepalive_two_streams_one_connection(mock, tmp_path):
    import http.client
    arms = tmp_path / "arms.json"
    arms.write_text(json.dumps({"champion": CH}))
    url, srv = start(mock, arms)
    c = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=10)
    body = json.dumps({"stream": True, "messages": [{"role": "user", "content": "x"}]})
    socks = []
    for _ in range(2):
        c.request("POST", "/v1/chat/completions", body, {"Content-Type": "application/json"})
        r = c.getresponse()
        assert r.status == 200 and (r.getheader("Connection") or "").lower() != "close"
        assert "data: [DONE]" in r.read().decode() and not r.will_close
        socks.append(id(c.sock))
    assert socks[0] == socks[1]
    srv.shutdown()


def test_pooled_upstream_reused_and_stale_retry(tmp_path):
    from http.server import BaseHTTPRequestHandler
    peers, mode = [], {"drop": False}

    class U(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def log_message(self, *a): pass
        def do_GET(self):
            peers.append(self.client_address[1])
            self.send_response(200); self.send_header("Content-Length", "2"); self.end_headers(); self.wfile.write(b"ok")
            self.close_connection = mode["drop"]
    up = ThreadingHTTPServer(("127.0.0.1", 0), U); threading.Thread(target=up.serve_forever, daemon=True).start()
    arms = tmp_path / "arms.json"; arms.write_text(json.dumps({}))
    url, srv = start(f"http://127.0.0.1:{up.server_port}", arms)
    get = lambda: urllib.request.urlopen(url + "/health", timeout=5).read()
    assert get() == b"ok" and get() == b"ok"
    assert peers[0] == peers[1]
    mode["drop"] = True
    assert get() == b"ok"
    time.sleep(0.2)
    assert get() == b"ok" and peers[3] != peers[2]
    srv.shutdown(); up.shutdown()


def _slot(kind):
    from http.server import BaseHTTPRequestHandler
    hits = []

    class S(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        def log_message(self, *a): pass
        def do_GET(self):
            b = b'{"status":"ok"}'
            self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0)); self.rfile.read(n); hits.append(kind)
            if kind == "hang":
                time.sleep(3); return
            b = json.dumps({"slot": kind}).encode()
            self.send_response(200 if kind == "ok" else 503); self.send_header("Content-Length", str(len(b))); self.send_header("Connection", "close"); self.end_headers(); self.wfile.write(b)
            self.close_connection = True
    srv = ThreadingHTTPServer(("127.0.0.1", 0), S)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_port}", hits


def _fo_proxy(tmp_path, active_url, urls, **kw):
    arms = tmp_path / "arms.json"
    arms.write_text(json.dumps({"upstream": active_url, "champion": {"name": "base", "lora": None}}))
    sl = CP.Slots(urls, interval=0.1, warm=False, standby_off=str(tmp_path / "standby-off.flag"))
    sl.check_once()
    px = ThreadingHTTPServer(("127.0.0.1", 0), CP.make_handler("http://127.0.0.1:1", CP.Arms(str(arms)), slots=sl, **kw))
    threading.Thread(target=px.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{px.server_port}", sl, px


def _post(url):
    req = urllib.request.Request(url + "/v1/chat/completions", json.dumps({"messages": [{"role": "user", "content": "x"}]}).encode(), {"Content-Type": "application/json"})
    r = urllib.request.urlopen(req, timeout=10)
    return r.headers, json.loads(r.read())


def test_failover_refused_then_standby_serves(tmp_path):
    a, ua, _ = _slot("ok"); b, ub, hb = _slot("ok")
    url, sl, px = _fo_proxy(tmp_path, ua, [ua, ub])
    assert _post(url)[1]["slot"] == "ok" and not hb
    a.shutdown(); a.server_close()
    t0 = time.time(); h, j = _post(url)
    assert j["slot"] == "ok" and hb == ["ok"] and h["X-Coach-Failover"] == "true" and time.time() - t0 < 1.0
    sl.check_once()
    assert not sl.is_up(ua) and sl.is_up(ub)
    _, j = _post(url); assert len(hb) == 2
    px.shutdown()


def test_failover_on_5xx_and_on_first_byte_timeout(tmp_path):
    a, ua, ha = _slot("503"); b, ub, hb = _slot("ok")
    url, sl, px = _fo_proxy(tmp_path, ua, [ua, ub])
    h, j = _post(url)
    assert ha == ["503"] and hb == ["ok"] and j["slot"] == "ok" and h["X-Coach-Failover"] == "true"
    px.shutdown()
    c, uc, hc = _slot("hang"); d, ud, hd = _slot("ok")
    url, sl, px = _fo_proxy(tmp_path, uc, [uc, ud], first_byte=0.5)
    t0 = time.time(); h, j = _post(url)
    assert hc == ["hang"] and hd == ["ok"] and j["slot"] == "ok" and 0.4 < time.time() - t0 < 1.5
    px.shutdown()


def test_no_failover_without_standby_and_retry_once_only(tmp_path):
    a, ua, ha = _slot("503"); b, ub, hb = _slot("503")
    url, sl, px = _fo_proxy(tmp_path, ua, [ua, ub])
    with pytest.raises(urllib.error.HTTPError) as e:
        _post(url)
    assert e.value.code == 503 and ha == ["503"] and hb == ["503"]
    px.shutdown()
    c, uc, hc = _slot("ok"); d, ud, hd = _slot("ok")
    (tmp_path / "standby-off.flag").write_text("x")
    url, sl, px = _fo_proxy(tmp_path, uc, [uc, ud])
    c.shutdown(); c.server_close()
    with pytest.raises(urllib.error.HTTPError) as e:
        _post(url)
    assert e.value.code == 502 and not hd
    px.shutdown()


def test_health_shows_active_and_standby(tmp_path):
    a, ua, _ = _slot("ok"); b, ub, _ = _slot("ok")
    url, sl, px = _fo_proxy(tmp_path, ub, [ua, ub])
    h = json.loads(urllib.request.urlopen(url + "/health", timeout=5).read())
    assert h["status"] == "ok" and h["mode"] == "active" and h["active"]["url"] == ub and h["active"]["up"]
    assert h["standby"]["url"] == ua and h["standby"]["up"] and h["failovers"] == 0
    a.shutdown(); a.server_close(); sl.check_once()
    h = json.loads(urllib.request.urlopen(url + "/health", timeout=5).read())
    assert h["standby"]["up"] is False and h["status"] == "ok"
    b.shutdown(); b.server_close(); sl.check_once()
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(url + "/health", timeout=5)
    assert e.value.code == 503
    px.shutdown()


def test_standby_warmup_on_up_transition(tmp_path):
    a, ua, ha = _slot("ok"); b, ub, hb = _slot("ok")
    sl = CP.Slots([ua, ub], interval=0.1, warm=True)
    sl.check_once()
    for _ in range(50):
        if sl.state[ub]["warm"] and sl.state[ua]["warm"]:
            break
        time.sleep(0.05)
    assert ha == ["ok"] and hb == ["ok"] and sl.state[ub]["warm"]
    sl.check_once(); assert len(ha) == 1 and len(hb) == 1
