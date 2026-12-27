#!/usr/bin/env python3
import http.server, json, shlex, os, pathlib, signal, subprocess, sys, threading, time, urllib.parse, urllib.request

HOME = pathlib.Path.home() / "cluster/voice-live"
SESS = HOME / "sessions"
PORT = int(os.environ.get("PRACTICE_PORT", "8794"))
LPORT = int(os.environ.get("PRACTICE_LPORT", "8793"))
sys.path.insert(0, str(HOME / "live"))
import panel  # noqa: E402
import labels_ui as LU  # noqa: E402   V9: label buttons, label 20, blind A/B
TOK = panel.token()
HTML = (HOME / "live/practice.html").read_text()
PRESETS = ["turn", "smooth", "fast", "interp", "strong", "raw"]
DEFAULT = "turn"
DESC = {"turn": "Speaks when you pause: never over you; stops when you start again (default).", "smooth": "Continuous clauses in your pace, no gaps. Starts about 4-5 s behind.", "fast": "Clause chunks, light polish. Lowest lag.", "interp": "Whole sentences, best English.",
        "strong": "Strongest rewrite.", "raw": "Your words, fillers cleaned, no rewrite."}
MEASURED = HOME / "stream/presets_measured.json"
proc = {"listen": None, "t0": 0, "p": None, "dir": None, "preset": None}
lock = threading.Lock()


TTS_HEALTH = os.environ.get("VOICE_LIVE_TTS_URL", "ws://100.100.0.10:8098/ws").replace("ws://", "http://").rsplit("/ws", 1)[0] + "/health"
RW_HEALTH = os.environ.get("VOICE_LIVE_RW_HEALTH", "http://100.100.0.10:8097/health")
models = {"label": "checking PC models...", "tts_ok": None, "rw_ok": None}


def _check_models():
    while True:
        st = {}
        for k, u in (("tts", TTS_HEALTH), ("rw", RW_HEALTH)):
            t0 = time.time()
            try:
                with urllib.request.urlopen(u, timeout=2) as r:
                    r.read()
                st[k + "_ok"], st[k + "_ms"] = True, round((time.time() - t0) * 1e3)
            except Exception as e:
                st[k + "_ok"], st[k + "_err"] = False, type(e).__name__
        if st["tts_ok"] and st["rw_ok"]:
            st["label"] = f"PC models warm (TTS {st['tts_ms']} ms, rewriter {st['rw_ms']} ms round trip)"
        else:
            down = [n for n, k in (("TTS", "tts_ok"), ("rewriter", "rw_ok")) if not st[k]]
            st["label"] = "PC down: " + " and ".join(down) + " not answering (no voice until it returns; start: ~/cluster/voice-live/vl pc-start)"
        models.clear()
        models.update(st, t=time.strftime("%H:%M:%S"))
        time.sleep(10)


def running():
    p = proc["p"]
    return p is not None and p.poll() is None


LISTEN = ["live", "captions", "pauses", "after"]


standby = {"p": None, "preset": None, "listen": None, "log": None, "dir": None}


def _cmd(preset, listen, d):
    return [str(HOME / ".venv/bin/python"), str(HOME / "live/live.py"), "--mode", "LIVE" if listen in ("live", "pauses") else "MUTE", "--hear", "pauses" if listen == "pauses" else "live", "--out", "default",
            "--prompt", str(HOME / "live/prompts/live_advanced_b2c1_v6live.txt"), "--guard", "advanced",
            "--session-dir", str(d), "--panel-hosts", "127.0.0.1", "--panel-port", str(LPORT), "--preset", preset] + shlex.split(os.environ.get("PRACTICE_EXTRA", ""))


def _standby_ready():
    p = standby["p"]
    if p is None or p.poll() is not None:
        return False
    try:
        return "[standby] ready" in standby["log"].read_text()
    except Exception:
        return False


def _kill_standby():
    p = standby["p"]
    standby.update(p=None)
    if p is not None and p.poll() is None:
        try:
            p.stdin.close()
            p.wait(3)
        except Exception:
            p.kill()
    for f in (standby.get("dir"), standby.get("log")):
        try:
            f.rmdir() if f and f.is_dir() else (f.unlink() if f and f.exists() and p is not None else None)
        except OSError:
            pass


def prestart(preset, listen):
    if os.environ.get("PRACTICE_STANDBY", "1") != "1":
        return
    with lock:
        if running():
            return
        if standby["p"] is not None and standby["p"].poll() is None and (standby["preset"], standby["listen"]) == (preset, listen):
            return
        _kill_standby()
        d = SESS / f".standby-{os.getpid()}"
        d.mkdir(parents=True, exist_ok=True)
        log = SESS / f".standby-{os.getpid()}.log"
        standby.update(preset=preset, listen=listen, log=log, dir=d,
                       p=subprocess.Popen(_cmd(preset, listen, d) + ["--standby"], stdin=subprocess.PIPE,
                                          stdout=open(log, "w"), stderr=subprocess.STDOUT))


def start(preset=DEFAULT, listen="live"):
    if listen not in LISTEN:
        listen = "live"
    if preset not in PRESETS:
        preset = DEFAULT
    with lock:
        if running():
            return
        d = SESS / time.strftime("%Y-%m-%d_%H-%M-%S")
        d.mkdir(parents=True, exist_ok=True)
        (d / "meta.json").write_text(json.dumps({"preset": preset, "listen": listen, "started": time.strftime("%Y-%m-%d %H:%M:%S")}))
        proc["preset"] = preset
        proc["listen"] = listen
        proc["t0"] = time.time()
        proc["dir"] = d
        if (standby["preset"], standby["listen"]) == (preset, listen) and _standby_ready():
            os.replace(standby["log"], d / "run.log")
            p = standby["p"]
            standby.update(p=None)
            p.stdin.write(f"go {d}\n".encode())
            p.stdin.flush()
            proc["p"] = p
            return
        _kill_standby()
        proc["p"] = subprocess.Popen(_cmd(preset, listen, d), stdin=subprocess.DEVNULL, stdout=open(d / "run.log", "w"), stderr=subprocess.STDOUT)


def loading():
    return running() and time.time() - proc["t0"] < 120 and not state()["ready"]


def stop(prewarm=True):
    with lock:
        p = proc["p"]
        if running():
            p.send_signal(signal.SIGTERM)
            try:
                p.wait(20)
            except subprocess.TimeoutExpired:
                p.kill()
    if prewarm and proc["preset"]:
        threading.Thread(target=prestart, args=(proc["preset"], proc["listen"]), daemon=True).start()


def presets():
    try:
        m = json.loads(MEASURED.read_text())
    except Exception:
        m = {}
    if isinstance(m.get("presets"), dict):
        m = m["presets"]
    return [{"name": n, "desc": DESC[n], "measured": m.get(n)} for n in PRESETS]


def state():
    if not running() and proc["preset"] and (standby["p"] is None or standby["p"].poll() is not None):
        threading.Thread(target=prestart, args=(proc["preset"], proc["listen"]), daemon=True).start()
    out = {"running": running(), "preset": proc["preset"] if running() else None, "listen": proc["listen"] if running() else None,
           "last": proc["dir"].name if proc["dir"] else None,
           "last_saved": bool(proc["dir"] and (proc["dir"] / "transcript.json").exists()), "ready": False, "phrases": [], "summary": {},
           "models": dict(models)}
    if out["running"]:
        try:
            r = urllib.request.urlopen(f"http://127.0.0.1:{LPORT}/state?k={TOK}", timeout=1)
            j = json.load(r)
            out.update(ready=True, phrases=j["phrases"], summary=j["summary"], mic_db=j.get("mic_db"),
                       input_device=j.get("input_device", ""), input_warning=j.get("input_warning", ""))
            if j.get("models"):
                out["models"] = {**out["models"], **j["models"]}
        except Exception:
            pass
    return out


def sessions():
    res = []
    for d in sorted(SESS.glob("*/"), reverse=True):
        t = d / "transcript.json"
        if t.exists() and (d / "mic.wav").exists():
            try:
                j = json.loads(t.read_text())
            except Exception:
                continue
            try:
                meta = json.loads((d / "meta.json").read_text())
            except Exception:
                meta = {}
            pre = meta.get("preset")
            res.append({"listen": meta.get("listen"), "preset": pre, "name": d.name, "seconds": j.get("seconds"), "summary": j.get("summary"), "phrases": j["phrases"]})
    return res


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json", extra=None):
        b = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def auth(self):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
        if q.get("k", [""])[0] != TOK:
            self.send(403, "forbidden", "text/plain")
            return False
        return True

    def do_GET(self):
        if not self.auth():
            return
        path = urllib.parse.unquote(urllib.parse.urlsplit(self.path).path)
        if path == "/":
            self.send(200, HTML, "text/html; charset=utf-8")
        elif path == "/api/state":
            self.send(200, json.dumps(state()))
        elif path == "/api/presets":
            self.send(200, json.dumps(presets()))
        elif path == "/api/sessions":
            self.send(200, json.dumps(sessions()))
        elif path == "/label20":
            self.send(200, (HOME / "live/label20.html").read_text(), "text/html; charset=utf-8")
        elif path == "/api/label20":
            self.send(200, json.dumps({"items": LU.label20(), "asr_verify": LU.asr_verify_cmd()}))
        elif path == "/api/labels":
            self.send(200, json.dumps(LU.given(urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("session", [None])[0])))
        elif path == "/api/ab":
            self.send(200, json.dumps(LU.ab_list()))
        elif path.startswith("/ab/") and path.count("/") == 2:
            h = LU.ab_sheet(path.split("/")[2])
            self.send(200, h, "text/html; charset=utf-8") if h else self.send(404, "no", "text/plain")
        elif path.startswith("/s/") and path.count("/") == 3:
            _, _, name, fn = path.split("/")
            f = (SESS / name / fn).resolve()
            if SESS.resolve() not in f.parents or fn not in ("mic.wav", "tts.wav") or not f.exists():
                return self.send(404, "no", "text/plain")
            data = f.read_bytes()
            rng = self.headers.get("Range")
            if rng and rng.startswith("bytes="):
                a, _, b = rng[6:].partition("-")
                a = int(a or 0)
                b = int(b) if b else len(data) - 1
                self.send(206, data[a:b + 1], "audio/wav", {"Content-Range": f"bytes {a}-{b}/{len(data)}", "Accept-Ranges": "bytes"})
            else:
                self.send(200, data, "audio/wav", {"Accept-Ranges": "bytes"})
        else:
            self.send(404, "no", "text/plain")

    def do_POST(self):
        if not self.auth():
            return
        path = urllib.parse.urlsplit(self.path).path
        pre = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("preset", [DEFAULT])[0]
        lis = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("listen", ["live"])[0]
        if path == "/api/start":
            if loading():
                return self.send(409, json.dumps({"busy": "loading"}))
            start(pre, lis)
        elif path == "/api/switch":
            if loading():
                return self.send(409, json.dumps({"busy": "loading"}))
            stop()
            start(pre, lis)
        elif path == "/api/stop":
            if loading():
                return self.send(409, json.dumps({"busy": "loading"}))
            stop()
        elif path in ("/api/signal", "/api/ab_import"):
            try:
                body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1 << 20)) or b"{}")
                qs = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                if path == "/api/signal":
                    out = LU.write_signal(qs.get("session", [""])[0], qs.get("pid", ["x"])[0], qs.get("kind", [""])[0], body.get("text"))
                else:
                    out = LU.ab_import(body)
                return self.send(200, json.dumps(out))
            except (ValueError, KeyError, TypeError, OSError, ImportError) as e:
                return self.send(400, json.dumps({"error": type(e).__name__}))
        else:
            return self.send(404, "no", "text/plain")
        self.send(200, json.dumps({"running": running()}))


if __name__ == "__main__":
    SESS.mkdir(exist_ok=True)
    threading.Thread(target=_check_models, daemon=True).start()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H)
    print(f"http://127.0.0.1:{PORT}/?k={TOK}", flush=True)
    signal.signal(signal.SIGTERM, lambda *a: (stop(False), _kill_standby(), os._exit(0)))
    threading.Thread(target=prestart, args=(DEFAULT, "live"), daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        stop(False)
        _kill_standby()
