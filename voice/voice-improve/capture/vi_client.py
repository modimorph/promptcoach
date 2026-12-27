import base64
import json
import os
import queue
import threading
import time
import urllib.request

URL = os.environ.get("VI_COLLECTOR", "http://127.0.0.1:18791")
_FLAG = r"C:\cluster\voice-improve\state\live.flag" if os.name == "nt" else "/mnt/c/cluster/voice-improve/state/live.flag"


class _Cap:
    def __init__(self):
        self.q = queue.Queue(maxsize=200)
        self.dropped = 0
        self.sent = 0
        self._last_touch = 0.0
        self._th = None
        self._tth = None
        self._touch_ev = threading.Event()
        self._lock = threading.Lock()

    def _start(self):
        with self._lock:
            if self._th is None:
                self._th = threading.Thread(target=self._run, daemon=True)
                self._th.start()

    def _run(self):
        while True:
            kind, rec, audio = self.q.get()
            try:
                if audio is not None:
                    rec["audio_b64"] = base64.b64encode(audio).decode()
                body = json.dumps(rec).encode()
                req = urllib.request.Request(f"{URL}/ingest/{kind}", data=body, method="POST",
                                             headers={"Content-Type": "application/json"})
                urllib.request.urlopen(req, timeout=3).read()
                self.sent += 1
            except Exception:
                self.dropped += 1

    def _put(self, kind, rec, audio=None):
        try:
            rec["t_epoch"] = round(time.time(), 3)
            self._start()
            self.q.put_nowait((kind, rec, audio))
        except Exception:
            self.dropped += 1

    def event(self, kind, utt, **fields):
        self._put(kind, {"utt": utt, **fields})

    def audio(self, kind, utt, data, **fields):
        self._put(kind, {"utt": utt, **fields}, audio=data)

    def touch_live(self):
        try:
            now = time.time()
            if now - self._last_touch < 5:
                return
            self._last_touch = now
            if self._tth is None:
                with self._lock:
                    if self._tth is None:
                        self._tth = threading.Thread(target=self._toucher, daemon=True)
                        self._tth.start()
            self._touch_ev.set()
        except Exception:
            pass

    def _toucher(self):
        while True:
            self._touch_ev.wait()
            self._touch_ev.clear()
            try:
                os.makedirs(os.path.dirname(_FLAG), exist_ok=True)
                with open(_FLAG, "a"):
                    pass
                os.utime(_FLAG, None)
            except Exception:
                pass

def is_eval(src):
    return str(src or "").lower() == "eval"


CAP = _Cap()
