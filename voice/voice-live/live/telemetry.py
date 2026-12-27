import json
import re
import threading
import time

FIELDS = (("asr_final", "t_asr"), ("rw_start", "t_rw0"), ("rw_end", "t_rw"), ("tts_first_push", "t_tts1"),
          ("play_start", "t_out1"), ("play_end", "t_outN"))


def _norm(t):
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


class Telemetry:
    def __init__(self, pipe, path):
        self.pipe = pipe
        self.path = path
        self.lock = threading.Lock()
        self.off = time.time() - time.monotonic()
        self.path.touch(mode=0o600)

    def t0(self):
        return getattr(self.pipe, "t0", None) or self.pipe.stats.t0

    def write(self, row):
        with self.lock, open(self.path, "a") as f:
            f.write(json.dumps(row) + "\n")

    def session(self, **kw):
        a = self.pipe.a
        self.write({"type": "session", "epoch": round(time.time(), 3), "preset": getattr(a, "preset", ""),
                    "engine": getattr(a, "engine", ""), "rewrite_url": getattr(a, "rewrite_url", ""),
                    "host": getattr(self.pipe, "host_state", None), **kw})

    def utt(self, pid):
        with self.pipe.stats.lock:
            p = dict(self.pipe.stats.ph.get(pid, {}))
        if not p:
            return
        t0 = self.t0()
        base = p.get("t_asr")
        row = {"type": "utt", "id": pid, "raw": p.get("raw"), "spoken": p.get("spoken"), "fallback": p.get("fallback", ""),
               "words": len(p.get("words") or []), "epoch_asr_final": round(base + self.off, 3) if base else None}
        for name, k in FIELDS:
            v = p.get(k)
            if isinstance(v, float):
                row["t_" + name] = round(v - t0, 3)
                if base:
                    row[name + "_ms"] = round((v - base) * 1e3)
        tts = getattr(self.pipe, "tts", None)
        lo = p.get("t_rw0") or base or 0
        hi = p.get("t_outN") or time.monotonic()
        sp = _norm(p.get("spoken") or "")
        reqs = [e for e in list(getattr(tts, "log", [])) if lo - 0.05 <= e["t_send"] <= hi and _norm(e.get("text", "")) in sp]
        row["tts_backend"] = "pc-ws" if hasattr(tts, "rtt_ms") else "mac-pocket"
        if reqs:
            r0 = reqs[0]
            row["t_tts_req"] = round(r0["t_send"] - t0, 3)
            if base:
                row["tts_req_ms"] = round((r0["t_send"] - base) * 1e3)
            if r0.get("t_first"):
                row["t_tts_first"] = round(r0["t_first"] - t0, 3)
                row["tts_first_ms"] = r0.get("first_ms")
                if r0.get("server_first_ms") is not None:
                    row["tts_net_ms"] = round(r0["first_ms"] - r0["server_first_ms"], 1)
            row["tts_reqs"] = [{k: e.get(k) for k in ("first_ms", "server_first_ms", "server_gen_ms", "samples", "attempt", "error")}
                               for e in reqs]
        self.write(row)


def attach(pipe, tag=None):
    import live
    tag = tag or time.strftime("%Y%m%d-%H%M%S")
    tel = Telemetry(pipe, live.HOME / "logs" / f"telemetry-{tag}.jsonl")
    orig = pipe.stats.done

    def done(pid):
        orig(pid)
        try:
            tel.utt(pid)
        except Exception as e:
            print("telemetry error", type(e).__name__, e, flush=True)
    pipe.stats.done = done
    return tel
