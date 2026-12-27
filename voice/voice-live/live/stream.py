import json
import pathlib
import queue
import re
import subprocess
import threading
import time

import numpy as np
from scipy.signal import resample_poly

import guard
import live
import rw_guard
from live import SR, now
from rewrite import Rewriter

HOME = pathlib.Path(__file__).resolve().parent.parent
APPLESTT = HOME / "stream/swift/applestt"

FILL = {"um", "uh", "ah", "er", "erm", "eh", "hmm", "hm", "mm", "mhm", "uhm", "umm", "uhh", "ahh"}
LEAD = {"so", "okay", "ok", "yes", "yeah", "well", "like", "right", "and", "but"}
LEAD_SOFT = {"so", "okay", "ok", "well"}
def _dict():
    try:
        return {w.strip().lower() for w in open("/usr/share/dict/words")}
    except OSError:
        return set()


DICT = _dict()
OPENERS = {"and", "but", "so", "because", "which", "who", "that", "when", "if", "then", "while", "although", "though",
           "since", "after", "before", "until", "or", "however"}
NORM = lambda w: re.sub(r"[^a-z0-9']", "", w.lower())
OPEN_END = OPENERS | FILL | {"a", "an", "the", "to", "of", "in", "on", "at", "for", "with", "about", "from", "by", "into",
                             "my", "your", "our", "their", "his", "her", "its", "this", "these", "those", "some", "any",
                             "is", "are", "was", "were", "am", "be", "been", "have", "has", "had", "do", "does", "did",
                             "will", "would", "can", "could", "should", "must", "i", "we", "you", "they", "he", "she",
                             "i'm", "we're", "you're", "they're", "it's", "very", "more", "most", "not", "don't", "like",
                             "than", "as", "also", "just", "really", "going", "gonna", "want", "need"}
SOFT_CUT = {"and", "but", "so", "because"}

STREAM_PROMPT = """You are a live interpreter turning a B1 speaker's English into polished C1 business English, first person, while he speaks.
You get the source so far, your interpretation so far, and the NEW source clause. Rewrite ONLY the NEW clause so it continues your interpretation naturally.
Every clause you output MUST sound clearly more advanced than the source:
- Replace basic words with precise C1 ones: get, make, do, have, give, go, say, talk, find, look, big, good, bad, very, many, a lot, thing, problem, need, want, try, check, finish, start, slow, cheap, expensive.
- Prefer C1 structures: participle clauses, "whereas", "while", "although", "consequently", "given that", "which", nominal phrases ("the delay in", "a reduction of").
- Fix every grammar error.
Strict limits:
- Keep every fact, number, name, negation, question, and who did what. Never add facts, reasons, judgements or details.
- Concise: about the same number of words as the new clause, at most two more. Advanced does not mean longer.
- Keep um, uh, hmm where they are, followed by a comma. Never add one. Drop repeated words and false starts.
- Never repeat your interpretation so far. Never answer a question; a question stays a question.
Examples (invented):
NEW: and the meeting was very long and nobody listen
Output: and the meeting dragged on while nobody was paying attention
NEW: uh, we need to look the numbers again before we decide
Output: uh, we need to re-examine the figures before reaching a decision
NEW: because the customer don't like the colour
Output: given that the customer is dissatisfied with the colour
NEW: we try to fix it but it still not work
Output: we attempted to resolve it, yet it remains faulty
NEW: can you send me it tomorrow?
Output: could you forward it to me tomorrow?
Output only the rewritten clause."""
STREAM_PROMPT_C1 = STREAM_PROMPT
STREAM_PROMPT = (pathlib.Path(__file__).resolve().parent / "prompts/stream_light_v1.txt").read_text().strip()


FILL_MAP = {"ah": "uh", "ahh": "uhh", "er": "uh", "erm": "um", "eh": "uh"}


def strip_fillers(tokens, prev_tail=(), keep_fillers=True):
    out = []
    for t in tokens:
        n = NORM(t)
        if not n:
            continue
        if n in FILL:
            if not keep_fillers:
                if out and t[-1:] in ".?!" and out[-1][-1:] not in ".?!,":
                    out[-1] = out[-1].rstrip(",") + t[-1]
                continue
            core = FILL_MAP.get(n, n)
            t = (core.capitalize() if t[:1].isupper() else core) + ("," if not t[-1:] in ".?!" else t[-1])
        out.append(t)
    if not keep_fillers:
        res, clause_start = [], not prev_tail or prev_tail[-1][-1:] in ".?!,"
        for i, t in enumerate(out):
            n = NORM(t)
            if clause_start and (n in LEAD_SOFT or (n in LEAD and t.endswith(","))) and i + 1 < len(out):
                continue
            res.append(t)
            clause_start = t[-1:] in ".?!,"
        out = res
    hist = [NORM(x) for x in prev_tail if NORM(x) not in FILL]
    kept = []
    for t in out:
        kept.append(t)
        if NORM(t) in FILL:
            continue
        for n in (4, 3, 2, 1):
            seq = hist + [NORM(x) for x in kept if NORM(x) not in FILL]
            if len(seq) >= 2 * n and seq[-n:] == seq[-2 * n:-n]:
                cnt, j = 0, len(kept) - 1
                while j >= 0 and cnt < n:
                    if NORM(kept[j]) not in FILL:
                        cnt += 1
                        del kept[j]
                    j -= 1
                break
    return kept


FILLER_INLINE = re.compile(r"\b([Uu]mm?|[Uu]hh?|[Hh]mm+|[Uu]hm)\b[,.]*")
def _inline_filler(m_):
    w = m_.group(1)
    if w.lower().startswith("h"):
        return ("H" if w[0].isupper() else "h") + "mmm,"
    return w + "..."


ORD = {"1st": "first", "2nd": "second", "3rd": "third", "4th": "fourth", "5th": "fifth"}
PRON_ONE = re.compile(r"\b(first|second|third|other|new|old|this|that|each|which|the same|another|last|next)\s+one\b", re.I)


_U = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
      "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
      "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
      "eighty": 80, "ninety": 90}
_M = {"hundred": 100, "thousand": 1000, "million": 1000000, "billion": 1000000000}


_SCALE = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12}


def _scaled_digits(s):
    def f(m_):
        v = float(m_.group(1)) * _SCALE[m_.group(2).lower()]
        return str(int(round(v)))
    return re.sub(r"\b(\d+(?:\.\d+)?)\s+(thousand|million|billion|trillion)\b", f, s, flags=re.I)


def asr_cleanup(s):
    s = re.sub(r"(\d)\s*(bill|mill|thous)0{2,}\b", lambda m_: m_.group(1) + " " + {"bill": "billion", "mill": "million", "thous": "thousand"}[m_.group(2)], s)
    s = re.sub(r"\b(\d+\.\d*?[1-9])0{2,}\b", r"\1", s)
    s = re.sub(r"\b(\d+)\.0{2,}\b", r"\1", s)
    def big(m_):
        n = int(m_.group(0))
        for k, v in (("billion", 10 ** 9), ("million", 10 ** 6)):
            if n >= v and n % (v // 10) == 0:
                return f"{n / v:g} {k}"
        return m_.group(0)
    return re.sub(r"\b\d{7,}\b", big, s)


def _words2num(s):
    s = re.sub(r"(?<=\d),(?=\d{3})", "", s)
    out, cur, tot, inn = [], 0, 0, False
    for w in s.split() + ["#"]:
        k = w.lower().strip(",.?!")
        if k in _U and not (k == "one" and not inn and False):
            cur += _U[k]; inn = True
        elif k in _M and inn:
            cur = max(cur, 1) * _M[k]
            if _M[k] >= 1000:
                tot += cur; cur = 0
        else:
            if inn:
                out.append(str(tot + cur))
                tot = cur = 0; inn = False
            if w != "#":
                out.append(w)
    return " ".join(out)


def _gnorm(s):
    s = re.sub(r"\b(\d+(?:st|nd|rd|th))\b", lambda m: ORD.get(m.group(1).lower(), m.group(1)), s)
    s = PRON_ONE.sub(lambda m: m.group(1), s)
    s = re.sub(r"\bones?\b(?!\s+(?:hundred|thousand|million|billion|percent|dollars?|euros?|hours?|days?|weeks?|months?|years?|minutes?|times?|more))", "", s, flags=re.I)
    s = _words2num(s)
    s = _scaled_digits(s)
    return " ".join(w for w in s.split() if NORM(w) not in FILL)


def stream_guard(src, out, ratio):
    a, b = _gnorm(src), _gnorm(out)
    n = max(1, len(a.split()))
    return guard.check(a, b, dict(len_min=0.4, len_max=max(ratio + 0.3, (n + 3) / n), new_abs=99, new_frac=1.0, edit_max=1.0))


def split_fillers(text):
    out, cur = [], []
    for w in text.split():
        if NORM(w) in FILL:
            if cur:
                out.append(" ".join(cur))
            out.append(w)
            cur = []
        else:
            cur.append(w)
    if cur:
        out.append(" ".join(cur))
    return out or [text]


def drop_overlap(prev, out):
    pw, ow = [NORM(x) for x in prev.split()], out.split()
    on = [NORM(x) for x in ow]
    for n in range(min(len(pw), len(on) - 1), 0, -1):
        if pw[-n:] == on[:n] and n >= 2:
            return " ".join(ow[n:])
    return out


def tidy(words, sentence_start):
    s = " ".join(words).strip(" ,")
    s = re.sub(r",\s*([.?!])", r"\1", s)
    if not s:
        return ""
    if sentence_start:
        s = s[0].upper() + s[1:]
    return s


def wsola(x, speed, sr=SR, win_ms=30):
    if abs(speed - 1) < 1e-3 or len(x) < sr // 10:
        return x
    n = int(sr * win_ms / 1000)
    hop_out = n // 2
    hop_in = int(hop_out * speed)
    tol = int(sr * 0.008)
    w = np.hanning(n).astype(np.float32)
    out = np.zeros(int(len(x) / speed) + n, np.float32)
    norm = np.zeros_like(out)
    pos_in, pos_out, prev = 0, 0, None
    while pos_in + n + tol < len(x) and pos_out + n < len(out):
        if prev is None:
            best = pos_in
        else:
            lo, hi = max(0, pos_in - tol), min(len(x) - n, pos_in + tol)
            ref = x[prev + hop_out:prev + hop_out + n // 2]
            seg = x[lo:hi + n // 2]
            c = np.correlate(seg, ref, "valid") if len(seg) >= len(ref) else np.zeros(1)
            best = lo + int(np.argmax(c))
        out[pos_out:pos_out + n] += x[best:best + n] * w
        norm[pos_out:pos_out + n] += w
        prev = best
        pos_in += hop_in
        pos_out += hop_out
    norm[norm < 1e-3] = 1
    return (out / norm)[:pos_out]


def compress_silence(a, max_ms, thr=10 ** (-40 / 20)):
    n = len(a) // 480
    if n < 3:
        return a
    r = np.sqrt((a[:n * 480].reshape(n, 480) ** 2).mean(1)) > thr
    keep = int(max_ms / 10)
    out, run = [], []
    for i in range(n):
        f = a[i * 480:(i + 1) * 480]
        if r[i]:
            if run:
                out.extend(run[:keep // 2] + run[-(keep - keep // 2):] if len(run) > keep else run)
                run = []
            out.append(f)
        else:
            run.append(f)
    out.extend(run)
    out.append(a[n * 480:])
    return np.concatenate(out) if out else a


class SilenceCap:

    def __init__(self, max_ms, thr=10 ** (-40 / 20)):
        self.keep, self.thr, self.run = int(max_ms / 10), thr, 0

    def __call__(self, a):
        n = len(a) // 480
        out = []
        for i in range(n):
            f = a[i * 480:(i + 1) * 480]
            if np.sqrt((f ** 2).mean()) > self.thr:
                self.run = 0
                out.append(f)
            else:
                self.run += 1
                if self.run <= self.keep:
                    out.append(f)
        out.append(a[n * 480:])
        return np.concatenate(out) if out else a


def voiced_frames(a, thr):
    n = len(a) // 480
    if n == 0:
        return np.zeros(0, int)
    r = np.sqrt((a[:n * 480].reshape(n, 480) ** 2).mean(1))
    return np.nonzero(r > thr)[0]


LOCAL_RW = "http://127.0.0.1:8796/v1"


def pick_rewriter(choice, pc_url):
    import urllib.request
    def local_model():
        try:
            with urllib.request.urlopen(LOCAL_RW + "/models", timeout=0.3) as r:
                json.loads(r.read())
                return "default_model"
        except Exception:
            return None
    cur = pathlib.Path.home() / "cluster/models/mlx/local-rw-current"
    weak = cur.exists() and "0.6B" in str(cur.resolve())
    if choice == "auto" and weak:
        return pc_url, "coach"
    if choice in ("auto", "local"):
        m = local_model()
        if m:
            return LOCAL_RW, m
        if choice == "local":
            raise SystemExit("local rewrite server :8796 is not up")
        return pc_url, "coach"
    if choice == "pc":
        return pc_url, "coach"
    return choice, "coach"


KYUTAI_DIR = pathlib.Path.home() / "cluster/voice-live/models/kyutai-stt-1b"


def asr_cmd(kind):
    if kind == "kyutai":
        return [str(HOME / ".venv-stt/bin/python"), str(HOME / "stream/kyutai_stt.py"), str(KYUTAI_DIR)]
    return [str(APPLESTT), kind]


class StreamMixer(live.Mixer):

    def __init__(self, stats, mode, pipe):
        super().__init__(stats, mode)
        self.pipe = pipe
        self.idle_since = None
        self.last_bridge = 0.0
        self.bridges = 0
        self.bpid = -1
        self.trace = []

    gate_open = False
    hist = None
    events = None

    def pull(self, n, t_dac):
        if getattr(self.pipe.a, "play", "stream") == "turn" and self.mode == "LIVE":
            return self._pull_turn(n, t_dac)
        return self._pull_stream(n, t_dac)

    def _pull_turn(self, n, t_dac):
        out = np.zeros(n, np.float32)
        if self.events is None:
            self.events, self.hist = [], []
        a_ = self.pipe.a
        with self.lock:
            has = any(it[1] is not None for it in self.tts)
        if self.gate_open and self.voice_on and a_.barge != "off":
            self._barge(t_dac)
        elif not self.gate_open and has and self.pipe.turn_end_now(t_dac):
            self.gate_open = True
            self.events.append(("release", round(t_dac, 3), self.pipe.cue()))
        if self.gate_open:
            with self.lock:
                i = 0
                while self.tts and (i < n or self.tts[0][1] is None):
                    item = self.tts[0]
                    pid, a, p = item
                    if a is None:
                        self.tts.popleft()
                        self.hist = []
                        self.stats.set(pid, t_outN=t_dac + i / SR)
                        threading.Thread(target=self.stats.done, args=(pid,), daemon=True).start()
                        continue
                    if pid not in self.started:
                        self.started.add(pid)
                        self.stats.add_play(pid, t_dac + i / SR)
                        self.stats.set(pid, mode="LIVE")
                    if p == 0 and pid >= 0:
                        self.hist.append(item)
                    k = min(n - i, len(a) - p)
                    out[i:i + k] = a[p:p + k]
                    item[2] += k
                    i += k
                    if item[2] >= len(a):
                        self.tts.popleft()
                empty = not self.tts
            if empty and not self.pipe.busy():
                self.gate_open = False
                self.events.append(("drained", round(t_dac, 3)))
        if self.rec:
            self.rec.tts(t_dac, out)
        return out

    def _barge(self, t_dac):
        self.gate_open = False
        with self.lock:
            cur = self.hist[0][0] if self.hist else None
            if self.pipe.a.barge == "rewind" and self.hist:
                queued = {id(it) for it in self.tts}
                for it in self.hist:
                    it[2] = 0
                for it in reversed([it for it in self.hist if id(it) not in queued]):
                    self.tts.appendleft(it)
                self.started.discard(cur)
            elif self.pipe.a.barge == "drop" and cur is not None:
                while self.tts and self.tts[0][0] == cur and self.tts[0][1] is not None:
                    self.tts.popleft()
            self.hist = []
        self.events.append(("barge", round(t_dac, 3), cur))

    def _pull_stream(self, n, t_dac):
        with self.lock:
            empty = not self.tts
            real = any(it[0] >= 0 and it[1] is not None for it in self.tts)
            head = self.tts[0][0] if self.tts else None
        bok = self.pipe.bridge_ok()
        if self.trace is not None:
            self.trace.append((round(t_dac, 3), int(empty), int(bok), head))
        if empty and bok and self.pipe.a.bridge:
            if self.idle_since is None:
                self.idle_since = t_dac
            elif t_dac - self.idle_since > self.pipe.a.bridge_after and t_dac - self.last_bridge > 0.12:
                self.nbridge = getattr(self, "nbridge", 0) + 1
                snip = self.pipe.bridge_snip(self.nbridge)
                if snip is not None:
                    self.bpid -= 1
                    with self.lock:
                        self.tts.append([self.bpid, snip, 0])
                    self.last_bridge = t_dac + len(snip) / SR
                    self.bridges += 1
        elif not empty or not bok:
            self.idle_since = None
            if real:
                self.nbridge = 0
        return live.Mixer.pull(self, n, t_dac)


class AppleASR:

    def __init__(self, kind, on_result):
        cmd = asr_cmd(kind)
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
        self.on_result = on_result
        self.ready = threading.Event()
        self.eof = threading.Event()
        self.lock = threading.Lock()
        self.samples = 0
        self.t_audio0 = None
        threading.Thread(target=self._read, daemon=True).start()
        if not self.ready.wait(120):
            raise SystemExit("applestt did not start")

    def _read(self):
        for line in self.p.stdout:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            d["t"] = now()
            if d.get("ready"):
                self.ready.set()
            elif d.get("eof"):
                self.eof.set()
            elif "text" in d:
                self.on_result(d)
            elif d.get("error"):
                print("[asr] error", d["error"], flush=True)
        self.eof.set()

    def feed(self, blk48, t):
        a16 = blk48.reshape(-1, 3).mean(1) if len(blk48) % 3 == 0 else resample_poly(blk48, 1, 3)
        with self.lock:
            if self.t_audio0 is None:
                self.t_audio0 = t
            self.samples += len(a16)
            try:
                self.p.stdin.write((np.clip(a16, -1, 1) * 32767).astype("<i2").tobytes())
            except (BrokenPipeError, ValueError):
                pass

    def finish(self, timeout=8):
        with self.lock:
            try:
                self.p.stdin.close()
            except Exception:
                pass
        self.eof.wait(timeout)


class Feeder:
    active = False
    sil = 99

    def __init__(self, asr):
        import webrtcvad
        self.asr = asr
        self.vad = webrtcvad.Vad(2)
        self.buf = np.zeros(0, np.float32)
        self.last_voice = now()
        self.voiced_since = None
        self.active_s = 0.0

    def feed(self, blk48, t):
        self.asr.feed(blk48, t)
        self.buf = np.concatenate([self.buf, blk48])
        while len(self.buf) >= 1440:
            f = self.buf[:1440].reshape(-1, 3).mean(1)
            self.buf = self.buf[1440:]
            if self.vad.is_speech((np.clip(f, -1, 1) * 32767).astype(np.int16).tobytes(), 16000):
                self.last_voice = t
            if t - self.last_voice < 1.5:
                self.active_s += 0.03


class StreamPipeline(live.Pipeline):
    def __init__(self, a):
        self.a = a
        import os
        os.makedirs(HOME / "logs", exist_ok=True)
        tag = time.strftime("%Y%m%d-%H%M%S")
        self.cap_tag = tag
        self.logpath = HOME / "logs" / f"chunks-{tag}.jsonl"
        self.logpath.touch(mode=0o600)
        self.stats = live.Stats(self.logpath)
        self.mixer = StreamMixer(self.stats, a.mode, self)
        self.rec = live.Recorder(a.session_dir) if a.session_dir else None
        self.mixer.rec = self.rec
        self.stop = threading.Event()
        self._collect = None
        self.text_q = queue.Queue()
        self.tts_q = queue.Queue()
        self.lock = threading.Lock()
        self.committed = []
        self.seg_base = 0
        self.prev_h = None
        self.first_seen = {}
        self.pending = []
        self.last_commit = now()
        self.src_hist, self.out_hist = [], []
        self.prev_tail = []
        self.sentence_start = True
        rw_prompt = a.prompt_text if (a.prompt_text and a.stream_prompt == "file") else (
            STREAM_PROMPT_C1 if a.stream_prompt == "c1" else STREAM_PROMPT)
        a.rewrite_url, rw_model = pick_rewriter(a.stream_rewrite_url, a.rewrite_url)
        print(f"rewrite endpoint: {a.rewrite_url} model={rw_model}", flush=True)
        self.rw = Rewriter(url=a.rewrite_url, timeout_s=a.rewrite_timeout, prompt=rw_prompt, model=rw_model)
        self.rw_prompt = rw_prompt
        self.guard_cfg = dict(len_min=0.4, len_max=a.max_ratio + 0.3, new_abs=99, new_frac=1.0, edit_max=1.0)
        import concurrent.futures
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=2)
        t_load = time.perf_counter()
        asr_box = {}
        th_asr = threading.Thread(target=lambda: asr_box.update(asr=AppleASR(a.asr, self.on_result)), daemon=True)
        th_asr.start()
        rw_box = {}
        th_rw = None
        if not a.no_rewrite:
            th_rw = threading.Thread(target=lambda: rw_box.update(w=self.rw.warm()), daemon=True)
            th_rw.start()
        import hosting
        import telemetry
        self.tts, self.voice, self.tts_sr, self.host_state = hosting.load_tts(a)
        self.telemetry = telemetry.attach(self, tag)
        th_asr.join(120)
        if "asr" not in asr_box:
            raise SystemExit("ASR did not start")
        self.asr = asr_box["asr"]
        if th_rw:
            th_rw.join(5)
            print("rewrite warm:", (rw_box.get("w") or (None, None, "no answer in 5 s"))[1:], flush=True)
        else:
            print("rewrite off (filler strip only)", flush=True)
        self.ep = Feeder(self.asr)
        print(f"[startup] ready in {time.perf_counter() - t_load:.1f} s", flush=True)
        self.telemetry.session(startup_ms=round((time.perf_counter() - t_load) * 1e3), rewrite_warm=(rw_box.get("w") or [None])[1:] if th_rw else None)
        threading.Thread(target=self.pause_worker, daemon=True).start()

    def on_result(self, d):
        h = d["text"].split()
        with self.lock:
            base = len(self.committed) - self.seg_base
            if d["final"]:
                self._commit(h[base:], d, final=True)
                self.seg_base = len(self.committed)
                self.prev_h = None
                return
            for i in range(base, len(h)):
                self.first_seen.setdefault((self.seg_base, i), d["a1"])
            self.last_h = (self.seg_base, h)
            for p_ in self.pending:
                if len(p_) > 4 and p_[3] == self.seg_base and p_[4] < len(h) and NORM(h[p_[4]]) == NORM(p_[0]):
                    p_[0] = h[p_[4]]
            k = 0
            if self.prev_h is not None:
                ph = self.prev_h
                while k < min(len(h), len(ph)) and NORM(h[k]) == NORM(ph[k]):
                    k += 1
            low = self.a.starve_commit and self.mixer.backlog_s() < self.a.starve_commit
            if (self.a.commit == "hold0d" or (self.a.fast_start and self._idle_out()) or low) and h:
                last = NORM(h[-1])
                k = max(k, len(h) if (last in DICT or last[:1].isdigit() or last in FILL) else len(h) - 1)
            if True:
                if k > base:
                    self._commit(h[base:k], d, final=False)
            self.prev_h = h

    def _commit(self, words, d, final):
        t = now()
        base = len(self.committed) - self.seg_base
        for j, w in enumerate(words):
            a1 = self.first_seen.get((self.seg_base, base + j), d["a1"])
            self.committed.append([w, t, a1])
            self.pending.append([w, t, a1, self.seg_base, base + j])
        if words:
            self.last_commit = t
        if self.a.chunking == "clause":
            if final and self.pending and self.pending[-1][0][-1:] in ".?!":
                self._emit_n(len(self.pending))
            return
        self._maybe_chunk(force=final)

    def _emit_n(self, n):
        ch, self.pending = self.pending[:n], self.pending[n:]
        self._emit([c[:3] for c in ch])

    def _clause_cut(self):
        P = self.pending
        if not P:
            return 0
        if self.a.seg == "sentence":
            return self._sentence_cut()
        nw = 0
        best = 0
        for i, p_ in enumerate(P):
            w = p_[0]
            if NORM(w) and NORM(w) not in FILL:
                nw += 1
            if w[-1:] in ".?!" and nw >= 1:
                return i + 1
            if w[-1:] in ",;:" and nw >= self.a.min_clause:
                best = i + 1
            nxt = P[i + 1][0] if i + 1 < len(P) else self._next_word()
            if nxt and NORM(nxt) in OPENERS and nw >= self.a.min_clause:
                best = max(best, i + 1)
            if nw >= self.a.max_clause:
                return best or i + 1
        if best:
            return best
        if self.a.fast_start and nw >= 1 and self._idle_out():
            self._start_chunk = True
            self._busy_until = now() + 1.5
            k, c = 0, 0
            for i, p_ in enumerate(P):
                if NORM(p_[0]) and NORM(p_[0]) not in FILL:
                    c += 1
                k = i + 1
                if c >= self.a.fast_start:
                    break
            return k
        if (self.a.starve_words and nw >= self.a.starve_words and self.mixer.backlog_s() < self.a.feed_ahead_s
                and self.text_q.qsize() == 0 and self.tts_q.qsize() == 0 and now() - self.ep.last_voice < 0.3
                and getattr(self, "_out_active", False)):
            return len(P)
        silent = now() - self.ep.last_voice
        if silent > self.a.pause_s and now() - self.last_commit > 0.15 and (nw >= max(1, self.a.min_clause // 2) or silent > self.a.long_pause):
            seg, h = getattr(self, "last_h", (None, []))
            if seg == self.seg_base:
                k = len(self.committed) - self.seg_base
                if k < len(h):
                    self._commit(h[k:], {"a1": 0}, final=False)
            return len(self.pending)
        if self.a.idle_cut_s and now() - self.last_commit > self.a.idle_cut_s:
            return len(P)
        return 0

    def _tail_words(self):
        words = [p_[0] for p_ in self.pending]
        seg, h = getattr(self, "last_h", (None, []))
        if seg == self.seg_base:
            words += h[len(self.committed) - self.seg_base:]
        return words or list(self.prev_tail[-1:])

    def cue(self, words=None):
        if words is None:
            return getattr(self, "_cue", "end")
        if not words:
            return "end"
        last = words[-1]
        if last[-1:] in ".?!":
            return "end"
        if last[-1:] in ",;:" or NORM(last) in OPEN_END:
            return "open"
        return "mid"

    def turn_silence(self, t=None):
        return (t if t is not None else now()) - self.mixer.last_voice_t

    def turn_end_now(self, t=None, words=None):
        c = self.cue(words)
        need = {"end": self.a.turn_sil, "mid": self.a.turn_sil_mid, "open": self.a.turn_sil_long}[c]
        return self.turn_silence(t) >= need

    def busy(self):
        return bool(self.pending) or self.text_q.qsize() > 0 or self.tts_q.qsize() > 0 or getattr(self, "_tts_busy", False)

    def _sentence_cut(self):
        P = self.pending
        nw, soft = 0, 0
        for i, p_ in enumerate(P):
            w = p_[0]
            if NORM(w) and NORM(w) not in FILL:
                nw += 1
            if w[-1:] in ".?!" and nw >= 1:
                return i + 1
            if nw >= 8 and w[-1:] in ",;:":
                soft = i + 1
            nxt = P[i + 1][0] if i + 1 < len(P) else None
            if nw >= 8 and nxt and NORM(nxt) in SOFT_CUT:
                soft = i + 1
            if nw >= self.a.max_clause:
                return soft or i + 1
        tail = self._tail_words()
        c, sil = self.cue(tail), self.turn_silence()
        early = (c == "end" and self.a.turn_precut and sil >= self.a.turn_precut) or \
                (c == "mid" and self.a.turn_precut_mid and sil >= self.a.turn_precut_mid)
        if now() - self.last_commit > 0.15 and (early or self.turn_end_now(words=tail)):
            seg, h = getattr(self, "last_h", (None, []))
            if seg == self.seg_base:
                k = len(self.committed) - self.seg_base
                if k < len(h):
                    self._commit(h[k:], {"a1": 0}, final=False)
            return len(self.pending)
        return 0

    def _idle_out(self):
        return self.mixer.backlog_s() == 0 and now() - getattr(self, "_busy_until", 0) > self.a.turn_gap \
            and self.text_q.qsize() == 0 and self.tts_q.qsize() == 0

    def _next_word(self):
        seg, h = getattr(self, "last_h", (None, []))
        if seg != self.seg_base:
            return None
        k = len(self.committed) - self.seg_base
        return h[k] if k < len(h) else None

    def _maybe_chunk(self, force=False):
        while self.pending:
            cut = None
            n = 0
            for i, (w, *_r) in enumerate(self.pending):
                if NORM(w) and NORM(w) not in FILL:
                    n += 1
                if w[-1:] in ".?!" and n >= 1 or (w[-1:] in ",;:" and n >= self.a.min_words) or n >= self.a.max_words:
                    cut = i + 1
                    break
            if cut is None:
                if force:
                    cut = len(self.pending)
                else:
                    return
            self._emit_n(cut)

    def pause_worker(self):
        while not self.stop.is_set():
            time.sleep(0.05)
            with self.lock:
                if self.a.play == "turn":
                    self._cue = self.cue(self._tail_words())
                if self.a.chunking == "clause":
                    n = self._clause_cut()
                    if n:
                        self._emit_n(n)
                    continue
                nw = sum(1 for w, *_r in self.pending if NORM(w) and NORM(w) not in FILL)
                ahead = self.mixer.backlog_s() + 0.5 * (self.text_q.qsize() + self.tts_q.qsize())
                burst_done = (self.a.emit_each_commit and nw >= self.a.min_emit and now() - self.last_commit > self.a.hold_s
                              and (ahead < self.a.feed_ahead_s or nw >= self.a.max_words))
                if self.pending and (burst_done or now() - self.last_commit > self.a.pause_s):
                    self._emit_n(len(self.pending))

    def _emit(self, ch):
        words = asr_cleanup(" ".join(w for w, _, _ in ch)).split()
        kept = strip_fillers(words, self.prev_tail, keep_fillers=not self.a.drop_fillers)
        raw = " ".join(words)
        t_src = (self.asr.t_audio0 or now()) + ch[0][2]
        pid = self.stats.new(t_start=t_src, t_end=t_src, t_commit=ch[0][1], t_commitN=ch[-1][1], raw=raw,
                             mode=self.mixer.mode)
        self.stats.set(pid, words=words)
        self.prev_tail = (self.prev_tail + words)[-8:]
        if not kept:
            self.stats.set(pid, spoken="", fallback="all filler")
            self.stats.done(pid)
            return
        clean = tidy(kept, self.sentence_start)
        self.sentence_start = clean[-1:] in ".?!"
        start = getattr(self, "_start_chunk", False)
        self._start_chunk = False
        self.stats.set(pid, start=start)
        self.text_q.put((pid, clean))

    def text_worker(self):
        last_rw = time.monotonic()
        while not self.stop.is_set():
            try:
                pid, clean = self.text_q.get(timeout=0.2)
            except queue.Empty:
                if not self.a.no_rewrite and time.monotonic() - last_rw > 15:
                    self.rw.ping()
                    last_rw = time.monotonic()
                continue
            last_rw = time.monotonic()
            self.stats.set(pid, t_asr=now(), t_rw0=now())
            out, ms, err = None, 0, "rewrite off"
            is_start = self.stats.ph.get(pid, {}).get("start")
            if is_start:
                err = "start chunk (spoken at once)"
            if not self.a.no_rewrite and not is_start:
                src = " ".join(self.src_hist)[-300:]
                mine = " ".join(self.out_hist)[-300:]
                user = f"Source so far: {src or '(start)'}\nYour interpretation so far: {mine or '(start)'}\nNEW source words: {clean}"
                fut = self.pool.submit(self._rw_call, user, len(clean.split()), live._cap_headers(self.cap_tag, pid))
                try:
                    out, ms, err = fut.result(timeout=self.a.rewrite_timeout)
                except Exception:
                    out, ms, err = None, self.a.rewrite_timeout * 1e3, "deadline"
                    self.rw = Rewriter(url=self.a.rewrite_url, timeout_s=self.a.rewrite_timeout, prompt=self.rw_prompt, model=self.rw.model)
            if out:
                out = drop_overlap(" ".join(self.out_hist[-2:]), out) or None
                if out is None:
                    err = "overlap"
            fb = ""
            if out is None:
                fb = ("start" if is_start else "rewrite_error: " + err) if not self.a.no_rewrite else "strip"
            else:
                try:
                    ok, why = stream_guard(clean, out, self.a.max_ratio)
                    if ok and self.a.stream_prompt != "c1":
                        ok, why, m = rw_guard.check(clean, out)
                        self.stats.set(pid, rw_edit=m["edit"])
                        why = "register " + why if why else why
                except Exception as e:
                    ok, why = False, "guard_error " + type(e).__name__
                if not ok:
                    fb = "guard: " + why
            spoken = clean if fb else out
            self.src_hist.append(clean)
            self.out_hist.append(spoken)
            self.stats.set(pid, spoken=spoken, rewrite=out, fallback=fb, t_rw=now(), rw_ms=round(ms))
            self.tts_q.put((pid, spoken))

    def _rw_call(self, user, nwords, hdr=None):
        rw = self.rw
        body = {"model": rw.model, "temperature": 0.1, "max_tokens": int(nwords * 2 * self.a.max_ratio) + 10,
                "stream": False, "chat_template_kwargs": {"enable_thinking": False},
                "messages": [{"role": "system", "content": self.rw_prompt}, {"role": "user", "content": user}]}
        t0 = time.perf_counter()
        try:
            c = rw._conn()
            c.timeout = self.a.rewrite_timeout
            c.request("POST", rw.path, json.dumps(body), {"Content-Type": "application/json", **(hdr or {})})
            r = c.getresponse()
            data = r.read()
            if r.status != 200:
                raise RuntimeError(f"HTTP {r.status}")
            txt = json.loads(data)["choices"][0]["message"]["content"].strip().strip('"').strip()
            txt = txt.split("\n")[0].strip()
            return txt, (time.perf_counter() - t0) * 1e3, ""
        except Exception as e:
            rw.conn = None
            return None, (time.perf_counter() - t0) * 1e3, type(e).__name__

    def tts_worker(self):
        fade = int(SR * 0.005)
        thr = 10 ** (-40 / 20)
        while not self.stop.is_set():
            try:
                pid, text = self.tts_q.get(timeout=0.2)
            except queue.Empty:
                self._tts_busy = False
                continue
            self._tts_busy = True
            backlog = self.mixer.backlog_s()
            if backlog >= self.a.catchup_lo:
                speed = min(self.a.catchup_speed, self.a.base_speed + self.a.catchup_gain * (backlog - self.a.catchup_lo))
            else:
                speed = max(self.a.min_speed, self.a.base_speed - self.a.stretch_gain * (self.a.catchup_lo - backlog))
            self._collect = [] if self.a.rate_match else None
            if self.a.playout_delay > 0 and not self.a.rate_match:
                ph_ = self.stats.ph.get(pid, {})
                if self.a.sched_anchor == "end":
                    t_src = ph_.get("t_commitN", now()) - 0.9
                else:
                    t_src = ph_.get("t_start", now()) - 0.4
                start_at = now() + backlog
                hold = (t_src + self.a.playout_delay) - start_at
                if hold > 0.05:
                    self.sched_pid = getattr(self, "sched_pid", -100000) - 1
                    self.mixer.push_tts(self.sched_pid, np.zeros(int(SR * min(hold, self.a.playout_delay)), np.float32))
                    speed = self.a.base_speed
                else:
                    late = -hold
                    speed = self.a.base_speed if late <= 0.3 else min(self.a.catchup_speed, self.a.base_speed + self.a.catchup_gain * (late - 0.3))
                self.stats.set(pid, sched_hold=round(hold, 3))
            if not self.a.filler_split:
                text = FILLER_INLINE.sub(_inline_filler, text)
            segs = split_fillers(text) if self.a.filler_split else [text]
            first = True
            self._pushed = 0
            fills = []
            try:
                for si, seg in enumerate(segs):
                    is_f = NORM(seg) in FILL
                    if is_f:
                        fills.append([round(self._pushed / SR, 3), 0.0])
                    seg_start = self._pushed
                    snip = self._filler_snip(seg) if is_f else None
                    if snip is not None:
                        self._push(pid, np.concatenate([snip, np.zeros(int(SR * 0.08), np.float32)]), speed, first)
                        first = False
                        fills[-1][1] = round((self._pushed - seg_start) / SR, 3)
                        continue
                    tts_text = (seg.strip(" ,").capitalize() + ".") if is_f else (seg if seg[-1:] in ".?!,;:" else seg + ",")
                    lead, held = True, None
                    for ch in self.tts.generate_audio_stream(self.voice, tts_text, frames_after_eos=1,
                                                             **live._tts_cap(self.tts, self.cap_tag, pid)):
                        a = ch.squeeze().numpy().astype(np.float32)
                        a = resample_poly(a, 2, 1).astype(np.float32) if self.tts_sr == 24000 else resample_poly(a, SR, self.tts_sr).astype(np.float32)
                        if lead:
                            idx = voiced_frames(a, thr)
                            if not len(idx):
                                continue
                            a = a[max(0, idx[0] * 480 - fade):]
                            a[:fade] *= np.linspace(0, 1, min(fade, len(a)), dtype=np.float32)[:len(a[:fade])]
                            lead = False
                        if held is not None:
                            self._push(pid, held, speed, first)
                            first = False
                        held = a
                    if held is not None:
                        idx = voiced_frames(held, thr)
                        held = held[:(idx[-1] + 1) * 480 + fade] if len(idx) else held[:0]
                        if len(held) > fade:
                            held[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)
                        last = si == len(segs) - 1
                        gap = (self.a.join_sentence_ms if text[-1:] in ".?!" else self.a.join_ms) if last else (120 if is_f else 60)
                        if backlog > self.a.catchup_lo and last:
                            gap = 0
                        held = np.concatenate([held, np.zeros(int(SR * gap / 1000), np.float32)])
                        self._push(pid, held, speed, first)
                        first = False
                    if is_f:
                        fills[-1][1] = round((self._pushed - seg_start) / SR, 3)
                self.stats.set(pid, fillers_at=fills)
            except Exception as e:
                self.stats.set(pid, fallback=f"tts_error {type(e).__name__}")
            if self._collect is not None:
                self._flush_rate_matched(pid)
            self.mixer.push_tts(pid, None)

    def _flush_rate_matched(self, pid):
        parts, self._collect = self._collect, None
        if not parts:
            return
        a = np.concatenate(parts)
        if self.a.max_pause_ms > 0:
            a = SilenceCap(self.a.max_pause_ms)(a)
        out_dur = len(a) / SR
        ph_ = self.stats.ph.get(pid, {})
        t0_src = ph_.get("t_start", now()) - 0.4
        nw_all = sum(1 for w in self.committed if NORM(w[0]) and NORM(w[0]) not in FILL)
        spw = (self.ep.active_s / nw_all) if nw_all >= 10 else 0.3
        spw = min(0.6, max(0.18, spw))
        nsrc = sum(1 for w in (ph_.get("words") or []) if NORM(w) and NORM(w) not in FILL)
        src_dur = max(0.4, nsrc * spw)
        backlog = self.mixer.backlog_s()
        start_at = now() + backlog
        hold = (t0_src + self.a.playout_delay) - start_at
        new_turn = backlog == 0 and now() - getattr(self, "_busy_until", 0) > self.a.turn_gap
        if new_turn and hold > 0.05:
            self.sched_pid = getattr(self, "sched_pid", -100000) - 1
            self.mixer.push_tts(self.sched_pid, np.zeros(int(SR * min(hold, self.a.playout_delay)), np.float32))
            speed = 1.0
        else:
            pace = out_dur / max(0.3, src_dur)
            steer = 1.0 - self.a.steer_gain * hold
            speed = min(self.a.rate_max, max(self.a.rate_min, 0.5 * pace + 0.5 * steer))
        target = out_dur / speed
        self.stats.set(pid, sched_hold=round(hold, 3), src_dur=round(src_dur, 2), out_dur=round(out_dur, 2), spw=round(spw, 3))
        self._push(pid, a, speed, True, raw=True)

    def bridge_ok(self):
        ep = getattr(self, "ep", None)
        return bool(ep) and getattr(self, "_out_active", False) and now() - ep.last_voice < 0.7

    def bridge_snip(self, nth):
        if not hasattr(self, "_bsn"):
            import soundfile as sf
            self._bsn = {}
            for k in ("breath", "um"):
                f = HOME / "voice/fillers" / f"{k}.wav"
                if f.exists():
                    self._bsn[k] = sf.read(f, dtype="float32")[0] * self.a.gain
        k = "um" if (nth % 2 == 0 and self.a.bridge == 2) else "breath"
        if nth > 4:
            return None
        return self._bsn.get(k)

    def _filler_snip(self, seg):
        if not hasattr(self, "_fsn"):
            import soundfile as sf
            self._fsn = {}
            for k in ("uh", "um", "hmm"):
                f = HOME / "voice/fillers" / f"{k}.wav"
                if f.exists():
                    self._fsn[k] = sf.read(f, dtype="float32")[0]
        n = NORM(seg)
        k = "um" if n.startswith("um") or n in ("erm", "mm") else "hmm" if n.startswith("hm") or n == "mhm" else "uh"
        return self._fsn.get(k)

    def _push(self, pid, a, speed, first, raw=False):
        if self._collect is not None and not raw:
            self._collect.append(a)
            return
        if raw:
            a = wsola(a, speed) if abs(speed - 1) > 0.02 else a
            self.stats.set(pid, t_tts1=now(), speed=round(speed, 3), mode=self.mixer.mode)
            self._pushed = getattr(self, "_pushed", 0) + len(a)
            self._out_active = True
            self._busy_until = now() + self.mixer.backlog_s() + len(a) / SR
            self.mixer.push_tts(pid, a * self.a.gain)
            return
        if self.a.dyn_speed and not self.a.playout_delay:
            backlog = self.mixer.backlog_s()
            starving = self.text_q.qsize() == 0 and self.tts_q.qsize() == 0 and not self.pending
            if backlog >= self.a.catchup_lo:
                speed = min(self.a.catchup_speed, self.a.base_speed + self.a.catchup_gain * (backlog - self.a.catchup_lo))
            elif starving or backlog < self.a.slow_below:
                speed = self.a.min_speed if starving or backlog < self.a.slow_below / 2 else (self.a.min_speed + self.a.base_speed) / 2
            else:
                speed = self.a.base_speed
        if self.a.max_pause_ms > 0:
            if not hasattr(self, "_cap"):
                self._cap = SilenceCap(self.a.max_pause_ms)
            a = self._cap(a)
        if speed != 1.0:
            a = wsola(a, speed)
        if first and self.a.lead_in > 0 and now() - getattr(self, "_busy_until", 0) > 0.8:
            self.mixer.push_tts(pid, np.zeros(int(SR * self.a.lead_in), np.float32))
        if first:
            self.stats.set(pid, t_tts1=now(), speed=speed, mode=self.mixer.mode)
        self._pushed = getattr(self, "_pushed", 0) + len(a)
        self._out_active = True
        self._busy_until = now() + self.mixer.backlog_s() + len(a) / SR
        self.mixer.push_tts(pid, a * self.a.gain)

    def run_file_input(self, path):
        super().run_file_input(path)
        self.asr.finish()
        time.sleep(0.2)
        with self.lock:
            if self.pending:
                self._emit_n(len(self.pending))

    def run(self):
        try:
            super().run()
        finally:
            t0 = getattr(self, "t0", None)
            if self.rec is not None and getattr(self.mixer, "trace", None):
                try:
                    s0 = min([x[0][0] for x in (self.rec.m, self.rec.t) if x])
                    tr = [(round(t - s0, 3), e, b, h) for t, e, b, h in self.mixer.trace]
                    pathlib.Path(self.a.session_dir, "mixer_trace.json").write_text(json.dumps(
                        {"cols": ["t_s", "queue_empty", "bridge_ok", "head_pid"], "rows": tr}))
                except Exception as e:
                    print("trace write failed", e, flush=True)
            if t0 is not None:
                with open(str(self.logpath).replace("chunks-", "chunktimes-"), "w") as f:
                    def rel(k, v):
                        if k.startswith("t_") and isinstance(v, float):
                            return round(v - t0, 3)
                        if k.startswith("t_") and isinstance(v, list):
                            return [round(x - t0, 3) for x in v]
                        return v
                    for p in self.stats.ph.values():
                        f.write(json.dumps({k: rel(k, v) for k, v in p.items() if k != "final"}) + "\n")
                if self.mixer.events:
                    with open(str(self.logpath).replace("chunks-", "turnevents-"), "w") as f:
                        json.dump([[e[0], round(e[1] - t0, 3), *e[2:]] for e in self.mixer.events], f)
            try:
                self.asr.p.kill()
            except Exception:
                pass
