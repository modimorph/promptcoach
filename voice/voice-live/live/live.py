#!/usr/bin/env python3
"""voice-live: microphone -> phrase endpointing -> speech to text -> rewrite with guard -> speech."""
import argparse
import collections
import io
import json
import os
import pathlib
import queue
import select
import sys
import termios
import threading
import time
import tty
import uuid

import numpy as np
import soundfile as sf
import webrtcvad
from scipy.signal import resample_poly

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import guard  # noqa: E402
import panel  # noqa: E402
from rewrite import Rewriter  # noqa: E402
try:
    sys.path.insert(0, str(pathlib.Path.home() / "cluster/voice-improve/capture"))
    import vi_mac  # noqa: E402
except Exception:                       # pragma: no cover
    vi_mac = None
_CUR = threading.local()


def _cap_headers(tag, pid):
    return vi_mac.headers(tag, pid) if vi_mac else {}


def _tts_cap(tts, tag, pid):
    try:
        if not getattr(tts, "accepts_cap", False):
            return {}
        h = _cap_headers(tag, pid)
        if not h.get("X-VL-Utt"):
            return {}
        return {"utt": h["X-VL-Utt"], "src": h.get("X-VL-Src", "live"), "private": h.get("X-VL-Private") == "1"}
    except Exception:
        return {}

HOME = pathlib.Path(__file__).resolve().parent.parent
SR = 48000
BLK = 480
VSR = 16000
VFR = 480


def now():
    return time.monotonic()


class Stats:

    def __init__(self, logpath):
        self.lock = threading.Lock()
        self.ph = collections.OrderedDict()
        self.logpath = logpath
        self.t0 = now()

    def new(self, **kw):
        pid = len(self.ph) + 1
        with self.lock:
            self.ph[pid] = dict(id=pid, **kw)
        return pid

    def set(self, pid, **kw):
        with self.lock:
            if pid in self.ph:
                self.ph[pid].update(kw)

    def add_play(self, pid, t):
        with self.lock:
            if pid in self.ph:
                self.ph[pid].setdefault("t_plays", []).append(t)
                self.ph[pid].setdefault("t_out1", t)

    def done(self, pid):
        with self.lock:
            p = dict(self.ph.get(pid, {}))
        if not p:
            return
        e = p.get("t_end", 0)
        rec = {k: v for k, v in p.items() if not k.startswith("t_")}
        for k in ("t_endpoint", "t_asr", "t_rw0", "t_rw", "t_tts1", "t_out1", "t_outN"):
            if p.get(k):
                rec[k[2:] + "_ms"] = round((p[k] - e) * 1e3)
        rec["speech_end_s"] = round(e - self.t0, 3)
        with self.lock:
            self.ph[pid]["final"] = rec
        with open(self.logpath, "a") as f:
            f.write(json.dumps(rec) + "\n")

    def recent(self, n=12):
        with self.lock:
            items = list(self.ph.values())[-n:]
        out = []
        for p in reversed(items):
            f = p.get("final", {})
            out.append({"id": p["id"], "raw": p.get("raw", "..."), "spoken": p.get("spoken", ""),
                        "fallback": p.get("fallback", ""), "lag_ms": f.get("out1_ms"), "mode": p.get("mode", "")})
        return out

    def summary(self):
        with self.lock:
            fin = [p["final"] for p in self.ph.values() if "final" in p]
        def pct(k, q):
            v = sorted(x[k] for x in fin if x.get(k) is not None)
            return v[min(len(v) - 1, int(round(q * (len(v) - 1))))] if v else None
        return {"phrases": len(fin), "fallbacks": sum(1 for x in fin if x.get("fallback")),
                "out1_p50": pct("out1_ms", .5), "out1_p95": pct("out1_ms", .95), "out1_max": pct("out1_ms", 1),
                "outN_p50": pct("outN_ms", .5), "asr_p50": pct("asr_ms", .5), "rw_p50": pct("rw_ms", .5),
                "tts1_p50": pct("tts1_ms", .5)}


def read_voice_conf(path=None):
    path = pathlib.Path(path) if path else HOME / "voice.conf"
    for line in path.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if line.startswith("voice") and "=" in line:
            return line.split("=", 1)[1].strip().strip("\"'")
    raise SystemExit(f"no 'voice = ...' line in {path}")


def resolve_voice(v):
    p = pathlib.Path(v).expanduser() if ("/" in v or v.endswith((".wav", ".safetensors"))) else HOME / "pocket/languages/english/embeddings" / f"{v}.safetensors"
    if not p.exists():
        raise SystemExit(f"voice file not found: {p}")
    return p


PRESETS = {
    "smooth": dict(chunking="clause", min_clause=6, max_clause=14, starve_words=0, lead_in=0.0, playout_delay=3.8,
                   rate_match=1, rate_min=0.8, rate_max=1.25, rewrite_timeout=1.2, stream_rewrite_url="auto", bridge=0,
                   filler_split=0, fast_start=0, slow_below=0.0, starve_commit=0.0, max_pause_ms=250),
    "fast": dict(chunking="clause", min_clause=6, max_clause=14, starve_words=0, lead_in=0.0, playout_delay=3.8,
                 catchup_gain=0.25, catchup_speed=1.3, rewrite_timeout=1.2, stream_rewrite_url="auto", bridge=0,
                 filler_split=0, fast_start=0, slow_below=0.0, starve_commit=0.0),
    "interp": dict(chunking="clause", min_clause=99, max_clause=25, starve_words=0, lead_in=0.0, playout_delay=1.8, sched_anchor="end",
                   catchup_gain=0.2, catchup_speed=1.35, rewrite_timeout=2.5, max_ratio=1.0, stream_rewrite_url="auto",
                   bridge=0, filler_split=0, fast_start=0, pause_s=0.7, slow_below=0.0, starve_commit=0.0),
    "strong": dict(chunking="clause", min_clause=8, max_clause=18, starve_words=0, lead_in=0.0, playout_delay=4.4,
                   catchup_gain=0.25, catchup_speed=1.3, rewrite_timeout=1.5,
                   stream_rewrite_url=os.environ.get("VOICE_LIVE_STRONG_URL", "auto"), bridge=0, filler_split=0,
                   fast_start=0, slow_below=0.0, starve_commit=0.0),
    "raw": dict(chunking="clause", min_clause=6, max_clause=14, starve_words=0, lead_in=0.0, playout_delay=2.8,
                catchup_gain=0.25, catchup_speed=1.3, no_rewrite=True, bridge=0, filler_split=0, fast_start=0,
                slow_below=0.0, starve_commit=0.0),
    "turn": dict(chunking="clause", seg="sentence", play="turn", min_clause=99, max_clause=30, starve_words=0,
                 lead_in=0.0, playout_delay=0.0, rate_match=0, dyn_speed=0, base_speed=1.0, min_speed=1.0,
                 catchup_lo=6.0, catchup_gain=0.03, catchup_speed=1.15, rewrite_timeout=1.5, stream_rewrite_url="auto",
                 bridge=0, filler_split=0, fast_start=0, slow_below=0.0, starve_commit=0.0, join_sentence_ms=220,
                 turn_sil=1.0, turn_sil_mid=1.2, turn_sil_long=1.6, turn_precut=0.4, turn_precut_mid=0.6),
}
ADV_GUARD = dict(len_min=0.6, len_max=2.2, new_abs=99, new_frac=1.0, edit_max=0.97)


class Recorder:

    def __init__(self, d):
        self.d = pathlib.Path(d)
        self.d.mkdir(parents=True, exist_ok=True)
        self.m, self.t = [], []
        self.lock = threading.Lock()

    def mic(self, t, blk):
        with self.lock:
            self.m.append((t, blk.copy()))

    def tts(self, t, blk):
        with self.lock:
            self.t.append((t, blk.copy()))

    def _render(self, items, s0, n):
        a = np.zeros(n, np.float32)
        for t, b in items:
            i = int(round((t - s0) * SR))
            if i < 0:
                b, i = b[-i:], 0
            a[i:i + len(b)] = b[:max(0, n - i)]
        return a

    def finish(self, stats, t0, a):
        with self.lock:
            m, t = list(self.m), list(self.t)
        s0 = min([x[0][0] for x in (m, t) if x] or [t0])
        n = int(max([x[-1][0] - s0 + len(x[-1][1]) / SR for x in (m, t) if x] or [1]) * SR) + 1
        sf.write(self.d / "mic.wav", self._render(m, s0, n), SR, subtype="PCM_16")
        sf.write(self.d / "tts.wav", self._render(t, s0, n), SR, subtype="PCM_16")
        ph = []
        for p in stats.ph.values():
            f = p.get("final", {})
            ph.append({"id": p["id"], "start_s": round(p["t_start"] - s0, 3), "end_s": round(p["t_end"] - s0, 3),
                       "raw": p.get("raw", ""), "rewrite": p.get("rewrite"), "spoken": p.get("spoken", ""),
                       "fallback": p.get("fallback", ""), "lag_ms": f.get("out1_ms"),
                       "tts_start_s": round(p["t_out1"] - s0, 3) if p.get("t_out1") else None,
                       "tts_end_s": round(p["t_outN"] - s0, 3) if p.get("t_outN") else None,
                       "fillers_at": p.get("fillers_at"), "speed": p.get("speed")})
        (self.d / "transcript.json").write_text(json.dumps({"voice": str(a.voice), "sample_rate": SR, "seconds": round(n / SR, 2),
                                                           "summary": stats.summary(), "phrases": ph}, indent=1))
        print("wrote session", self.d, flush=True)


class Mixer:

    def __init__(self, stats, mode="MUTE"):
        self.lock = threading.Lock()
        self.mode = mode
        self.tts = collections.deque()
        self.raw = collections.deque()
        self.raw_n = 0
        self.stats = stats
        self.monitor_q = None
        self.started = set()
        self.raw_on = False
        self.in_level = 0.0
        self.hear = os.environ.get("VOICE_LIVE_HEAR", "live")
        self.gate_s = 0.7
        self.last_loud = 0.0
        self.gate_fixed = os.environ.get("VOICE_LIVE_GATE", "adaptive") == "fixed"
        self.gate_margin = float(os.environ.get("VOICE_LIVE_GATE_MARGIN", "10"))
        self.lv_hist = collections.deque(maxlen=800)
        self.floor_db = -60.0
        self.loud_win = collections.deque(maxlen=20)
        self.barge_need = int(os.environ.get("VOICE_LIVE_BARGE_BLOCKS", "14"))
        self.last_voice_t = 0.0
        self.voice_on = False
        self._nblk = 0
        self.heard = collections.deque()
        self.heard_n = 0
        self.raw_underruns = 0
        self.rec = None
        self.marks = []

    def set_mode(self, m):
        m = m.upper()
        if m in ("MUTE", "LIVE", "RAW"):
            self.mode = m
            print(f"\r[mode] {m}          ", flush=True)
        return self.mode

    def push_tts(self, pid, a48):
        with self.lock:
            self.tts.append([pid, a48, 0])

    def backlog_s(self):
        with self.lock:
            return sum(len(a) - p for _, a, p in self.tts if a is not None) / SR

    def gate_db(self):
        return -36.5 if self.gate_fixed else self.floor_db + self.gate_margin

    def push_raw(self, blk):
        self.in_level = float(np.sqrt(np.mean(blk ** 2)))
        db = 20 * np.log10(self.in_level + 1e-9)
        if db > -100:
            self.lv_hist.append(db)
        self._nblk += 1
        if self._nblk % 10 == 0 and len(self.lv_hist) >= 30:
            self.floor_db = float(min(-35.0, max(-80.0, np.percentile(self.lv_hist, 5))))
        loud = db > self.gate_db()
        self.loud_win.append(loud)
        t = now()
        if loud:
            self.last_loud = t
        k = sum(self.loud_win)
        if loud and k >= 3:
            self.last_voice_t = t
        self.voice_on = k >= self.barge_need
        with self.lock:
            self.raw.append(blk)
            self.raw_n += len(blk)
            while self.raw_n > SR * 0.06 and len(self.raw) > 1:
                self.raw_n -= len(self.raw.popleft())

    def _take_raw(self, n):
        out = np.zeros(n, np.float32)
        if not self.raw_on:
            if self.raw_n < SR * 0.02:
                return out
            self.raw_on = True
        if self.raw_n < n:
            self.raw_on = False
            self.raw_underruns += 1
            return out
        i = 0
        while i < n and self.raw:
            b = self.raw[0]
            k = min(n - i, len(b))
            out[i:i + k] = b[:k]
            if k < len(b):
                self.raw[0] = b[k:]
            else:
                self.raw.popleft()
            self.raw_n -= k
            i += k
        return out

    def pull(self, n, t_dac):
        out = np.zeros(n, np.float32)
        full = np.zeros(n, np.float32)
        mode = self.mode
        with self.lock:
            i = 0
            while self.tts and (i < n or self.tts[0][1] is None):
                item = self.tts[0]
                pid, a, p = item
                if a is None:
                    self.tts.popleft()
                    self.stats.set(pid, t_outN=t_dac + i / SR)
                    threading.Thread(target=self.stats.done, args=(pid,), daemon=True).start()
                    continue
                k = min(n - i, len(a) - p)
                if pid not in self.started:
                    self.started.add(pid)
                    self.stats.add_play(pid, t_dac + i / SR)
                    self.stats.set(pid, mode=mode)
                    if mode == "LIVE":
                        self.marks.append(i)
                full[i:i + k] = a[p:p + k]
                item[2] += k
                i += k
                if item[2] >= len(a):
                    self.tts.popleft()
            r = self._take_raw(n)
            if mode == "LIVE" and self.hear == "pauses":
                if i:
                    self.heard.append(full[:i].copy())
                    self.heard_n += i
                    while self.heard_n > SR * 30 and len(self.heard) > 1:
                        self.heard_n -= len(self.heard.popleft())
                if now() - (self.last_loud if self.gate_fixed else self.last_voice_t) >= self.gate_s:
                    j = 0
                    while j < n and self.heard:
                        b = self.heard[0]
                        k = min(n - j, len(b))
                        out[j:j + k] = b[:k]
                        if k < len(b):
                            self.heard[0] = b[k:]
                        else:
                            self.heard.popleft()
                        self.heard_n -= k
                        j += k
            elif mode == "LIVE":
                out[:] = full
        if self.rec:
            self.rec.tts(t_dac, full)
        if mode == "RAW":
            out[:] = r
        if mode == "MUTE":
            out[:] = 0
        if self.monitor_q is not None and mode != "MUTE":
            try:
                self.monitor_q.put_nowait(out.copy())
            except queue.Full:
                pass
        return out


class Endpointer:

    def __init__(self, on_phrase, silence_ms=300, aggr=2, min_speech_ms=350, max_s=9.0, preroll_ms=240):
        self.vad = webrtcvad.Vad(aggr)
        self.on_phrase = on_phrase
        self.sil_need = silence_ms // 30
        self.min_sp = min_speech_ms // 30
        self.max_fr = int(max_s * 1000 / 30)
        self.pre = collections.deque(maxlen=preroll_ms // 30)
        self.buf16 = np.zeros(0, np.float32)
        self.buf48 = np.zeros(0, np.float32)
        self.t_next = None
        self.active = False
        self.frames, self.hist = [], collections.deque(maxlen=5)
        self.sil = 0
        self.sp = 0
        self.t_last_voice = 0

    def feed(self, blk48, t0):
        if self.t_next is None:
            self.t_next = t0
        self.buf48 = np.concatenate([self.buf48, blk48])
        while len(self.buf48) >= VFR * 3:
            f48 = self.buf48[:VFR * 3]
            self.buf48 = self.buf48[VFR * 3:]
            f16 = f48.reshape(-1, 3).mean(1)
            t_f = self.t_next
            self.t_next += 0.03
            pcm = (np.clip(f16, -1, 1) * 32767).astype(np.int16).tobytes()
            v = self.vad.is_speech(pcm, VSR)
            self._step(f48, v, t_f)

    def _step(self, f48, v, t_f):
        self.hist.append(v)
        if not self.active:
            self.pre.append(f48)
            if sum(self.hist) >= 3:
                self.active = True
                self.frames = list(self.pre)
                self.sil = 0
                self.sp = sum(self.hist)
                self.t_start = t_f - 0.03 * (len(self.pre) - 1)
            return
        self.frames.append(f48)
        if v:
            self.sil = 0
            self.sp += 1
            self.t_last_voice = t_f + 0.03
        else:
            self.sil += 1
        if self.sil >= self.sil_need or len(self.frames) >= self.max_fr:
            self.active = False
            self.hist.clear()
            self.pre.clear()
            if self.sp >= self.min_sp:
                keep = len(self.frames) - max(0, self.sil - 3)
                audio = np.concatenate(self.frames[:keep])
                self.on_phrase(audio, self.t_start, self.t_last_voice, t_f + 0.03)
            self.frames = []


def wav_bytes(a16):
    b = io.BytesIO()
    sf.write(b, a16, VSR, format="WAV", subtype="PCM_16")
    return b.getvalue()


class STT:

    def __init__(self, url=os.environ.get("VOICE_LIVE_ASR_HOST", "100.100.0.10"), port=int(os.environ.get("VOICE_LIVE_ASR_PORT", "8790")), model="mlx-community/Qwen3-ASR-1.7B-8bit"):
        import http.client
        self.mk = lambda: http.client.HTTPConnection(url, port, timeout=20)
        self.conn = self.mk()
        self.model = model

    def transcribe(self, a16, hdr=None):
        bnd = uuid.uuid4().hex
        parts = []
        for k, v in (("model", self.model), ("language", "English")):
            parts.append(f'--{bnd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        parts.append(f'--{bnd}\r\nContent-Disposition: form-data; name="file"; filename="p.wav"\r\n'
                     f'Content-Type: audio/wav\r\n\r\n'.encode() + wav_bytes(a16) + b"\r\n")
        body = b"".join(parts) + f"--{bnd}--\r\n".encode()
        for attempt in (0, 1):
            try:
                self.conn.request("POST", "/v1/audio/transcriptions", body,
                                  {"Content-Type": f"multipart/form-data; boundary={bnd}", **(hdr or {})})
                r = self.conn.getresponse()
                return json.loads(r.read()).get("text", "").strip()
            except Exception:
                self.conn.close()
                self.conn = self.mk()
                if attempt:
                    raise


class UttRewriter(Rewriter):

    def _conn(self):
        if self.conn is None:
            import http.client

            class _C(http.client.HTTPConnection):
                def request(c, method, url, body=None, headers=None, **kw):
                    h = dict(headers or {})
                    h.update(getattr(_CUR, "hdr", None) or {})
                    return super().request(method, url, body, h, **kw)
            self.conn = _C(self.host, self.port, timeout=self.timeout_s)
        return self.conn


class Pipeline:
    def __init__(self, a):
        self.a = a
        os.makedirs(HOME / "logs", exist_ok=True)
        tag = time.strftime("%Y%m%d-%H%M%S")
        self.cap_tag = tag
        self.logpath = HOME / "logs" / f"phrases-{tag}.jsonl"
        self.logpath.touch(mode=0o600)
        self.stats = Stats(self.logpath)
        self.mixer = Mixer(self.stats, a.mode)
        self.ep = Endpointer(self.on_phrase, silence_ms=a.silence_ms)
        self.text_q = queue.Queue()
        self.tts_q = queue.Queue()
        self.stt = STT()
        self.rw = UttRewriter(url=a.rewrite_url, timeout_s=a.rewrite_timeout, prompt=a.prompt_text)
        self.prev = ""
        self.guard_cfg = ADV_GUARD if a.guard == "advanced" else None
        self.rec = Recorder(a.session_dir) if a.session_dir else None
        self.mixer.rec = self.rec
        import concurrent.futures
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=4)
        self.stop = threading.Event()
        print("loading Pocket TTS ...", flush=True)
        import hosting
        self.tts, self.voice, self.tts_sr, self.host_state = hosting.load_tts(a)
        list(self.tts.generate_audio_stream(self.voice, "Ready."))
        self.stt.transcribe(np.zeros(VSR // 2, np.float32))
        print("rewrite warm:", self.rw.warm()[1:], flush=True)

    def warm_worker(self):
        ping = STT()
        z = np.zeros(VSR // 10, np.float32)
        rwp = Rewriter(url=self.a.rewrite_url, timeout_s=2) if self.a.rw_keepwarm else None
        last_rw = 0.0
        while not self.stop.is_set():
            if rwp and self.ep.active and now() - last_rw > self.a.rw_keepwarm:
                last_rw = now()
                threading.Thread(target=rwp.ping, daemon=True).start()
            if self.a.stt_keepwarm and self.ep.active and self.ep.sil < 3:
                try:
                    ping.transcribe(z)
                except Exception:
                    pass
                time.sleep(self.a.stt_keepwarm)
            else:
                time.sleep(0.03)

    def on_phrase(self, a48, t_start, t_end, t_ep):
        pid = self.stats.new(t_start=t_start, t_end=t_end, t_endpoint=now(), mode=self.mixer.mode)
        self.text_q.put((pid, a48))

    def _rw_utt(self, hdr, raw_c, prev):
        _CUR.hdr = hdr
        return self.rw.rewrite(raw_c, prev)

    def text_worker(self):
        while not self.stop.is_set():
            try:
                pid, a48 = self.text_q.get(timeout=0.2)
            except queue.Empty:
                continue
            a16 = resample_poly(a48, 1, 3).astype(np.float32)
            try:
                raw = self.stt.transcribe(a16, _cap_headers(self.cap_tag, pid))
            except Exception as e:
                self.stats.set(pid, raw="", fallback="stt_error " + type(e).__name__, t_asr=now())
                self.stats.done(pid)
                continue
            self.stats.set(pid, raw=raw, t_asr=now())
            raw_c = guard.clean_raw(raw)
            if not raw_c or len(guard.words(raw_c)) == 0:
                self.stats.set(pid, fallback="empty")
                self.stats.done(pid)
                continue
            self.stats.set(pid, t_rw0=now())
            if self.a.no_rewrite:
                out, ms, err = None, 0, "rewrite off"
            else:
                fut = self.pool.submit(self._rw_utt, _cap_headers(self.cap_tag, pid), raw_c, self.prev)
                try:
                    out, ms, err = fut.result(timeout=self.a.rewrite_timeout)
                except Exception:
                    out, ms, err = None, self.a.rewrite_timeout * 1e3, "deadline"
                    self.rw = UttRewriter(url=self.a.rewrite_url, timeout_s=self.a.rewrite_timeout, prompt=self.a.prompt_text)
            fb = ""
            if out is None:
                fb = "rewrite_error: " + err
            else:
                try:
                    ok, why = guard.check(raw_c, out, self.guard_cfg)
                except Exception as e:
                    ok, why = False, "guard_error " + type(e).__name__
                if not ok:
                    fb = "guard: " + why
            spoken = raw_c if fb else out
            self.stats.set(pid, spoken=spoken, fallback=fb, t_rw=now(), rw_ms=round(ms), rewrite=out,
                           rw_server_ms=round(self.rw.last_timings.get("predicted_ms", 0) + self.rw.last_timings.get("prompt_ms", 0)))
            self.prev = spoken
            self.tts_q.put((pid, spoken))

    def tts_worker(self):
        while not self.stop.is_set():
            try:
                pid, text = self.tts_q.get(timeout=0.2)
            except queue.Empty:
                continue
            first = True
            speed = 1.0
            if self.a.catchup and self.mixer.backlog_s() > self.a.catchup:
                speed = 1.1
            try:
                for ch in self.tts.generate_audio_stream(self.voice, text, **_tts_cap(self.tts, self.cap_tag, pid)):
                    a = ch.squeeze().numpy().astype(np.float32)
                    up, down = (2, 1) if self.tts_sr == 24000 else (SR, self.tts_sr)
                    if speed != 1.0:
                        up, down = 20, 11
                    a48 = resample_poly(a, up, down).astype(np.float32) * self.a.gain
                    if first:
                        self.stats.set(pid, t_tts1=now(), speed=speed, mode=self.mixer.mode)
                        first = False
                    self.mixer.push_tts(pid, a48)
            except Exception as e:
                self.stats.set(pid, fallback=f"tts_error {type(e).__name__}")
            self.mixer.push_tts(pid, None)

    def run_file_input(self, path):
        a, sr = sf.read(path, dtype="float32", always_2d=True)
        a = a.mean(1)
        if sr != SR:
            a = resample_poly(a, SR, sr).astype(np.float32)
        t0 = self.t0
        for i in range(0, len(a) - BLK + 1, BLK):
            t = t0 + i / SR
            d = t - now()
            if d > 0:
                time.sleep(d)
            blk = a[i:i + BLK]
            self.ep.feed(blk, t)
            self.mixer.push_raw(blk)
            if self.rec:
                self.rec.mic(t, blk)
            if self.stop.is_set():
                break
        self.ep.feed(np.zeros(SR, np.float32), t0 + len(a) / SR)

    def run(self):
        a = self.a
        threading.Thread(target=self.text_worker, daemon=True).start()
        threading.Thread(target=self.tts_worker, daemon=True).start()
        threading.Thread(target=self.warm_worker, daemon=True).start()
        self.panel = panel.start(self, a.panel_hosts, a.panel_port)
        import sounddevice as sd
        self.t0 = now() + 0.2
        self.clicked = False
        streams = []
        file_sink = a.out.startswith("file:")
        if file_sink:
            self.sink_frames = []
            threading.Thread(target=self.file_sink, daemon=True).start()
        else:
            dev = None if a.out == "default" else find_device(sd, a.out, out=True)
            def ocb(outdata, frames, ti, status):
                t_dac = now() + max(0.0, ti.outputBufferDacTime - ti.currentTime)
                o = self.mixer.pull(frames, t_dac)
                outdata[:] = np.repeat(o[:, None], outdata.shape[1], 1)
                if a.sync_click:
                    outdata[:, 1] = 0.0
                    for m in self.mixer.marks:
                        outdata[m:m + 48, 1] = 0.3
                    self.mixer.marks.clear()
                if a.sync_click and not self.clicked and t_dac + frames / SR >= self.t0:
                    j = max(0, int((self.t0 - t_dac) * SR))
                    outdata[j:j + 240, 1] = 0.9
                    self.clicked = True
            streams.append(sd.OutputStream(device=dev, samplerate=SR, channels=2, blocksize=BLK, latency="low",
                                           dtype="float32", callback=ocb))
        if a.monitor:
            mdev = find_device(sd, a.monitor, out=True)
            self.mixer.monitor_q = queue.Queue(maxsize=50)
            def mcb(outdata, frames, ti, status):
                try:
                    o = self.mixer.monitor_q.get_nowait()
                    outdata[:len(o), 0] = o[:frames]
                    outdata[len(o):, 0] = 0
                except queue.Empty:
                    outdata[:] = 0
            streams.append(sd.OutputStream(device=mdev, samplerate=SR, channels=1, blocksize=BLK, dtype="float32",
                                           callback=mcb))
        if a.inp == "mic":
            idev, self.input_name, self.input_warn = pick_input(sd, a.mic)
            print(f"[input] {self.input_name}{'  WARNING: ' + self.input_warn if self.input_warn else ''}", flush=True)
            def icb(indata, frames, ti, status):
                t = now() - max(0.0, ti.currentTime - ti.inputBufferAdcTime)
                blk = indata[:, 0].copy()
                self.mixer.push_raw(blk)
                self.ep.feed(blk, t)
                if self.rec:
                    self.rec.mic(t, blk)
            streams.append(sd.InputStream(device=idev, samplerate=SR, channels=1, blocksize=BLK, latency="low",
                                          dtype="float32", callback=icb))
        for s in streams:
            s.start()
        print(f"[mode] {self.mixer.mode}  out={a.out}  in={a.inp}  log={self.logpath}", flush=True)
        try:
            if a.inp != "mic":
                self.run_file_input(a.inp)
                deadline = now() + 120
                while now() < deadline and (not self.text_q.empty() or not self.tts_q.empty() or len(self.mixer.tts) > 0
                                            or any("final" not in p and p.get("spoken") for p in self.stats.ph.values())):
                    time.sleep(0.1)
                time.sleep(0.5)
            else:
                self.keys()
        except KeyboardInterrupt:
            pass
        self.stop.set()
        for s in streams:
            s.stop()
            s.close()
        if file_sink:
            time.sleep(0.05)
            self.write_sink(a.out[5:])
        if self.rec:
            self.rec.finish(self.stats, self.t0, a)
        s = self.stats.summary()
        s["log"] = str(self.logpath)
        (HOME / "logs" / (self.logpath.stem.replace("phrases", "summary") + ".json")).write_text(json.dumps(s, indent=1))
        print("SUMMARY", json.dumps(s), flush=True)

    def file_sink(self):
        k = 0
        while not self.stop.is_set():
            t = self.t0 + k * BLK / SR
            d = t - now()
            if d > 0:
                time.sleep(d)
            self.sink_frames.append(self.mixer.pull(BLK, t))
            k += 1

    def write_sink(self, path):
        a = np.concatenate(self.sink_frames) if self.sink_frames else np.zeros(1, np.float32)
        click = np.zeros_like(a)
        click[:240] = 0.9
        sf.write(path, np.stack([a, click], 1), SR, subtype="PCM_16")
        print("wrote", path, f"{len(a) / SR:.1f}s", flush=True)

    def keys(self):
        if not sys.stdin.isatty():
            while not self.stop.is_set():
                time.sleep(0.5)
            return
        fd = sys.stdin.fileno()
        old = termios.tcgetattr(fd)
        tty.setcbreak(fd)
        print("keys: m=MUTE  l=LIVE  r=RAW  q=quit", flush=True)
        try:
            while not self.stop.is_set():
                if select.select([sys.stdin], [], [], 0.2)[0]:
                    c = sys.stdin.read(1).lower()
                    if c == "q":
                        break
                    self.mixer.set_mode({"m": "MUTE", "l": "LIVE", "r": "RAW"}.get(c, self.mixer.mode))
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old)


def pick_input(sd, name):
    name = name or os.environ.get("VOICE_LIVE_MIC", "")
    devs = sd.query_devices()
    if not name and any("MacBook Pro Microphone" in d["name"] and d["max_input_channels"] > 0 for d in devs):
        name = "MacBook Pro Microphone"
    idx = find_device(sd, name, out=False) if name else sd.default.device[0]
    d = devs[idx]
    warn = ""
    if d["default_samplerate"] <= 24000 and "BlackHole" not in d["name"]:
        warn = f"{d['name']} runs at {int(d['default_samplerate'])} Hz: likely a Bluetooth headset mic (HFP). Use the MacBook mic."
    return (idx if name else None), d["name"], warn


def find_device(sd, name, out):
    for i, d in enumerate(sd.query_devices()):
        if name.lower() in d["name"].lower() and d["max_output_channels" if out else "max_input_channels"] > 0:
            return i
    sys.exit(f"audio device not found: {name!r}. Refusing to fall back to another device (never play aloud).")


def main():
    import signal
    signal.signal(signal.SIGTERM, lambda *a: (_ for _ in ()).throw(KeyboardInterrupt()))
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--in", dest="inp", default="mic", help="'mic' or a WAV file (test mode, real-time paced)")
    p.add_argument("--mic", default="", help="input device name part (default: env VOICE_LIVE_MIC, else 'MacBook Pro Microphone', else the system default)")
    p.add_argument("--out", default="BlackHole 2ch", help="output device name part, or file:OUT.wav (test sink)")
    p.add_argument("--listen", default="", help="hear-myself mode: send the AI voice to THIS device (name part, e.g. 'Headphones') instead of BlackHole. Name required; never falls back to speakers")
    p.add_argument("--prompt", default="", help="rewrite system prompt file (default: prompts/live_v1.txt)")
    p.add_argument("--guard", default="strict", choices=["strict", "advanced"], help="advanced = meaning guard tuned for level-raising rewrites (numbers, negation, question, names, meta kept; length and new words relaxed)")
    p.add_argument("--session-dir", default="", help="record mic.wav (raw mic), tts.wav (fluent voice), transcript.json here")
    p.add_argument("--hear", default="live", choices=["live", "pauses"], help="LIVE mode only: live = the fluent voice as it is made; pauses = buffer it and play only after 700 ms of mic silence (tts.wav always records the real-time voice)")
    p.add_argument("--monitor", default="", help="headphone monitor device name part (off by default)")
    p.add_argument("--mode", default="MUTE", choices=["MUTE", "LIVE", "RAW"])
    p.add_argument("--silence-ms", type=int, default=300)
    p.add_argument("--rewrite-url", default=os.environ.get("VOICE_LIVE_REWRITE_URL", "http://100.100.0.10:8097/v1"), help="PC rewriter (O3 21 Nov: dedicated voice-rw :8097; the prompt-coach :8085 is the old default)")
    p.add_argument("--rewrite-timeout", type=float, default=0.9, help="then speak cleaned raw text (probe: 0.9 s = 17%% fallback on the hotspot, 1.2 s = 8%%)")
    p.add_argument("--no-rewrite", action="store_true")
    p.add_argument("--rw-keepwarm", type=float, default=0.0, help="ping the rewrite server every N s while speaking (0 = off)")
    p.add_argument("--stt-keepwarm", type=float, default=0.4, help="gap between STT warm pings while speaking (0 = off)")
    p.add_argument("--voice", default=None, help="preset name or file path; default = voice.conf")
    p.add_argument("--gain", type=float, default=0.9)
    p.add_argument("--threads", type=int, default=4)
    p.add_argument("--tts", default=os.environ.get("VOICE_LIVE_TTS", "pc"), choices=["pc", "mac"],
                   help="pc = warm PC server (pc/vl_tts_server.py, default, the user's rule); mac = Pocket on the Mac CPU (needs the user's approval)")
    p.add_argument("--tts-fallback", default=os.environ.get("VOICE_LIVE_TTS_FALLBACK", "none"), choices=["none", "mac"],
                   help="when the PC TTS is down at start: none = no voice until it returns (default); mac = load Pocket on the Mac")
    p.add_argument("--standby", action="store_true", help="practice page pre-start: load everything, then wait for 'go DIR' on stdin before opening the mic")
    p.add_argument("--tts-url", default="", help="PC TTS WebSocket (default env VOICE_LIVE_TTS_URL or ws://100.100.0.10:8098/ws)")
    p.add_argument("--catchup", type=float, default=0.0, help="speed up 1.1x when backlog > N s (0 = off)")
    p.add_argument("--sync-click", action="store_true", help="test only: click on channel 2 at input sample 0")
    p.add_argument("--panel-port", type=int, default=8792)
    p.add_argument("--panel-hosts", default="127.0.0.1,100.100.1.2", help="comma list; '' = no panel")
    g = p.add_argument_group("streaming v1 (--engine stream)")
    g.add_argument("--engine", default=os.environ.get("VOICE_LIVE_ENGINE", "phrase"), choices=["phrase", "stream"],
                   help="phrase = v0 (VAD phrase -> ASR -> rewrite -> TTS); stream = v1 (speaks while he talks). Env VOICE_LIVE_ENGINE sets the default")
    g.add_argument("--asr", default="st", choices=["dt", "st", "kyutai"], help="Apple on-device: st = SpeechTranscriber (keeps um/uh), dt = DictationTranscriber (drops them)")
    g.add_argument("--drop-fillers", action="store_true", help="drop um/uh and discourse openers (default: keep fillers, the user 21 Nov 16:40)")
    g.add_argument("--emit-each-commit", type=int, default=1, help="1 = send each committed burst (ASR updates ~1/s) once it has --min-emit words; 0 = wait for punctuation or --max-words")
    g.add_argument("--chunking", default="clause", choices=["clause", "burst"], help="clause = wait-k at clause boundaries (rewrite gets a whole clause); burst = every ASR update (lowest lag, no restructuring)")
    g.add_argument("--filler-split", type=int, default=0, help="1 = speak um/uh as their own short TTS call (clearly voiced)")
    g.add_argument("--min-clause", type=int, default=4, help="clause mode: words before a comma/opener may cut")
    g.add_argument("--max-clause", type=int, default=9, help="clause mode: cut at this many words")
    g.add_argument("--min-emit", type=int, default=2, help="words (fillers not counted) before a burst is sent")
    g.add_argument("--commit", default="la2", choices=["la2", "hold0d"], help="la2 = LocalAgreement-2 (word final when 2 hypotheses agree); hold0d = also the newest word if it is a whole dictionary word (faster, more revisions)")
    g.add_argument("--stream-rewrite-url", default="auto", help="auto = Mac-local :8796 if up, else --rewrite-url (PC :8085); 'local', 'pc' or a URL")
    g.add_argument("--lead-in", type=float, default=0.0, help="silence (s) before the first chunk of a speech run: a jitter buffer against gaps (adds to lag)")
    g.add_argument("--starve-words", type=int, default=3, help="clause mode: cut early at this many words when the voice is about to run dry (0 = off)")
    g.add_argument("--feed-ahead-s", type=float, default=0.4, help="send the next chunk when less than this much speech is queued")
    g.add_argument("--hold-s", type=float, default=0.04, help="wait this long after the last committed word to collect the burst")
    g.add_argument("--base-speed", type=float, default=1.0, help="TTS speed with no backlog (WSOLA)")
    g.add_argument("--dyn-speed", type=int, default=1, help="1 = re-decide the speed for every audio piece from the live queue")
    g.add_argument("--starve-commit", type=float, default=0.4, help="queued audio (s) under which the newest ASR word is committed without waiting for agreement (0 = off)")
    g.add_argument("--slow-below", type=float, default=0.6, help="queued audio (s) under which the voice slows down (no inserted sounds)")
    g.add_argument("--min-speed", type=float, default=0.82, help="slowest stretch when the queue is nearly empty")
    g.add_argument("--stretch-gain", type=float, default=0.4, help="speed -= gain * (catchup-lo - backlog) below catchup-lo")
    g.add_argument("--catchup-gain", type=float, default=0.25, help="speed += gain * (backlog - catchup-lo)")
    g.add_argument("--stream-prompt", default="builtin", choices=["builtin", "c1", "file"], help="builtin = light fix that keeps his words (prompts/stream_light_v1.txt, O2 21 Nov); c1 = old C1 interpreter prompt; file = --prompt")
    g.add_argument("--min-words", type=int, default=3, help="commit a chunk at a comma once it has this many words")
    g.add_argument("--max-words", type=int, default=7, help="commit a chunk at this many words without punctuation")
    g.add_argument("--pause-s", type=float, default=0.6, help="commit what is pending after this long without a new word")
    g.add_argument("--max-ratio", type=float, default=1.1, help="rewrite length cap (output/input words)")
    g.add_argument("--join-ms", type=float, default=60, help="pause between chunks inside a sentence")
    g.add_argument("--join-sentence-ms", type=float, default=100, help="pause after a sentence end")
    g.add_argument("--catchup-lo", type=float, default=0.3, help="backlog (s) above which TTS speeds up a little")
    g.add_argument("--catchup-speed", type=float, default=1.45, help="max WSOLA speed (pitch kept)")
    g.add_argument("--fast-start", type=int, default=2, help="N > 0: the first N words of a speech run are committed early and spoken at once, without the rewrite; 0 = off")
    g.add_argument("--playout-delay", type=float, default=0.0, help="fixed-delay schedule (s): each clause starts at its source start + this; early = hold, late = speed up (0 = off)")
    g.add_argument("--rate-match", type=int, default=0, help="1 = synthesize each clause fully, then stretch it to HIS duration for that clause (smooth preset)")
    g.add_argument("--steer-gain", type=float, default=0.15, help="rate match: speed change per second ahead/behind the schedule")
    g.add_argument("--rate-min", type=float, default=0.8, help="rate match: slowest stretch")
    g.add_argument("--rate-max", type=float, default=1.3, help="rate match: fastest")
    g.add_argument("--sched-anchor", default="start", choices=["start", "end"], help="playout schedule anchor: his clause start (clauses) or his sentence end (interp)")
    g.add_argument("--turn-gap", type=float, default=2.0, help="voice idle this long = a new turn: the fast start applies (s)")
    g.add_argument("--long-pause", type=float, default=1.5, help="a pause this long sends even a 1-2 word fragment (s)")
    g.add_argument("--max-pause-ms", type=float, default=180, help="shorten silences inside the TTS audio to this (0 = off)")
    g.add_argument("--bridge", type=int, default=0, help="anti-stutter: 1 = soft breath from his recording when the voice runs dry while he talks; 2 = breath, then his 'um' if still dry; 0 = off")
    g.add_argument("--bridge-after", type=float, default=0.05, help="dry time (s) before a bridge plays")
    g.add_argument("--seg", default="clause", choices=["clause", "sentence"], help="sentence = cut only at . ? ! or at his turn end (turn preset); clause = the older clause rules")
    g.add_argument("--play", default="stream", choices=["stream", "turn"], help="turn = queue the voice while he speaks, play it when his turn ends, stop at once on barge-in (LIVE mode)")
    g.add_argument("--turn-sil", type=float, default=0.9, help="turn: silence (s) that ends his turn when the text ends a sentence")
    g.add_argument("--turn-sil-mid", type=float, default=1.2, help="turn: silence (s) when the text has no sentence-final cue")
    g.add_argument("--turn-sil-long", type=float, default=2.0, help="turn: silence (s) when the text looks unfinished (ends on and/the/to/um...)")
    g.add_argument("--turn-precut", type=float, default=0.4, help="turn: after this much silence, a tail that ends in . ? ! is cut and rewritten at once (the voice still waits for the turn end; 0 = off)")
    g.add_argument("--turn-precut-mid", type=float, default=0.0, help="turn: same for a tail with no cue (0 = off)")
    g.add_argument("--barge", default="rewind", choices=["rewind", "drop", "off"], help="turn: when he starts again mid-voice, stop at once; rewind = the sentence restarts at his next turn end, drop = it is skipped")
    g.add_argument("--idle-cut-s", type=float, default=2.5, help="clause seg: send pending words after this long with no new committed word (0 = off)")
    g.add_argument("--preset", default=os.environ.get("VOICE_LIVE_PRESET", ""), choices=["", "smooth", "fast", "interp", "strong", "raw", "turn"],
                   help="stream presets (the user 21 Nov): fast = clause chunks + light polish; interp = whole sentences, best English; "
                        "strong = clause chunks + strongest rewriter (PC 27B); raw = no rewrite, filler-keeping clean-up; "
                        "turn = whole sentences, voice only after his turn ends (O1, 21 Nov). Explicit flags win")
    pre = [x for x in sys.argv[1:] if x.startswith("--preset")]
    pname = (sys.argv[sys.argv.index("--preset") + 1] if "--preset" in sys.argv else
             pre[0].split("=", 1)[1] if pre and "=" in pre[0] else os.environ.get("VOICE_LIVE_PRESET", ""))
    if pname:
        p.set_defaults(engine="stream", **PRESETS[pname])
    a = p.parse_args()
    if a.engine == "stream" and "--rewrite-timeout" not in sys.argv and not pname:
        a.rewrite_timeout = 1.0
    if a.listen:
        a.out = a.listen
    os.environ["VOICE_LIVE_HEAR"] = a.hear
    a.prompt_text = pathlib.Path(a.prompt).read_text().strip() if a.prompt else None
    a.voice = a.voice or read_voice_conf()
    if a.engine == "stream":
        from stream import StreamPipeline
        pipe = StreamPipeline(a)
    else:
        pipe = Pipeline(a)
    if a.standby:
        import hosting
        hosting.standby_wait(pipe)
    pipe.run()


if __name__ == "__main__":
    main()
