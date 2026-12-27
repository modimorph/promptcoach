#!/usr/bin/env python3
import argparse, asyncio, json, os, pathlib, queue, struct, tempfile, threading, time

import random
import sys

import numpy as np
import torch

try:
    sys.path.append("/mnt/c/cluster/voice-improve/capture")
    from vi_client import CAP, is_eval
except Exception:                       # pragma: no cover
    class _NoCap:
        def event(self, *a, **k): pass
        def audio(self, *a, **k): pass
        def touch_live(self): pass
    CAP = _NoCap()

    def is_eval(src): return str(src or '').lower() == 'eval'

CHAMPION = "/mnt/c/cluster/voice-improve/tts/champion.json"
SAMPLE_P = 0.10


def _wsl_path(p):
    p = str(p).replace("\\", "/")
    return "/mnt/" + p[0].lower() + p[2:] if len(p) > 2 and p[1] == ":" else p

CFG_TMPL = """weights_path: https://127.0.0.1:9/none.safetensors
weights_path_without_voice_cloning: {w}/model.safetensors
default_temperature: 0.3
replace_characters:
  '\u2019': "'"
  '\u2018': "'"
flow_lm:
  insert_bos_before_voice: true
  dtype: float32
  flow: {{depth: 6, dim: 512}}
  transformer: {{d_model: 1024, hidden_scale: 4, max_period: 10000, num_heads: 16, num_layers: 6}}
  lookup_table: {{dim: 1024, n_bins: 4000, tokenizer: tokenizers, tokenizer_path: {w}/tokenizer.json}}
mimi:
  dtype: float32
  sample_rate: 24000
  inner_dim: 32
  outer_dim: 512
  channels: 1
  frame_rate: 12.5
  seanet: {{dimension: 512, channels: 1, n_filters: 64, n_residual_layers: 1, ratios: [6, 5, 4], kernel_size: 7,
           residual_kernel_size: 3, last_kernel_size: 3, dilation_base: 2, pad_mode: constant, compress: 2}}
  transformer: {{d_model: 512, num_heads: 8, num_layers: 2, layer_scale: 0.01, context: 250, dim_feedforward: 2048,
                input_dimension: 512, output_dimensions: [512]}}
  quantizer: {{dimension: 32, output_dimension: 512}}
"""


class Engine:

    def __init__(self, a):
        from pocket_tts import TTSModel
        self.a = a
        self.mlock = threading.Lock()
        torch.set_num_threads(a.threads)
        t0 = time.perf_counter()
        cfg = pathlib.Path(tempfile.gettempdir()) / "vl_pocket_config.yaml"
        cfg.write_text(CFG_TMPL.format(w=a.weights.replace("\\", "/").rstrip("/")), encoding="utf-8")
        self.model = TTSModel.load_model(config=str(cfg))
        if a.device != "cpu":
            self.model = self.model.to(a.device)
        self.voice = self.model.get_state_for_audio_prompt(a.voice)
        self.voice_id = pathlib.Path(a.voice).stem
        self.champion = getattr(a, "champion", CHAMPION)
        self.reload_voice(first=True)
        self.sr = self.model.sample_rate
        self.load_ms = round((time.perf_counter() - t0) * 1e3)
        self.q = queue.Queue()
        self.last_use = time.monotonic()
        self.synths = 0
        self.firsts = []
        self.t_start = time.monotonic()
        t1 = time.perf_counter()
        for txt in ("Ready.", "Hello everyone, thanks for joining today."):
            list(self.model.generate_audio_stream(self.voice, txt, frames_after_eos=1))
        self.warm_ms = round((time.perf_counter() - t1) * 1e3)
        threading.Thread(target=self._worker, daemon=True).start()
        threading.Thread(target=self._keepwarm, daemon=True).start()
        print(f"[tts] device={a.device} load_ms={self.load_ms} warm_ms={self.warm_ms} sr={self.sr}", flush=True)

    def reload_voice(self, first=False):
        try:
            f = pathlib.Path(self.champion)
            if not f.exists():
                return {"ok": True, "changed": False, "voice_id": self.voice_id, "note": "no champion file"}
            c = json.loads(f.read_text())
            vp = _wsl_path(c["voice"])
            vid = str(c.get("id") or pathlib.Path(vp).stem)
            if vid == self.voice_id and not first:
                return {"ok": True, "changed": False, "voice_id": vid}
            with self.mlock:
                st = self.model.get_state_for_audio_prompt(vp)
            self.voice, self.voice_id = st, vid
            return {"ok": True, "changed": True, "voice_id": vid}
        except Exception as e:
            return {"ok": False, "voice_id": self.voice_id, "error": f"{type(e).__name__}: {str(e)[:100]}"}

    def submit(self, text, on_chunk, on_done, stop=None):
        self.q.put((text, on_chunk, on_done, stop or threading.Event()))

    def _worker(self):
        while True:
            text, on_chunk, on_done, stop = self.q.get()
            info = {"first_ms": None, "samples": 0, "voice_id": self.voice_id}
            t0 = time.perf_counter()
            try:
                if not stop.is_set():
                    with self.mlock:
                        info["voice_id"] = self.voice_id
                        for ch in self.model.generate_audio_stream(self.voice, text, frames_after_eos=1, stop=stop):
                            a = ch.detach().float().cpu().numpy().reshape(-1)
                            if info["first_ms"] is None:
                                info["first_ms"] = round((time.perf_counter() - t0) * 1e3, 1)
                            info["samples"] += len(a)
                            on_chunk((np.clip(a, -1, 1) * 32767).astype("<i2").tobytes())
            except Exception as e:
                info["error"] = f"{type(e).__name__}: {str(e)[:120]}"
            info["gen_ms"] = round((time.perf_counter() - t0) * 1e3, 1)
            self.last_use = time.monotonic()
            self.synths += 1
            if info["first_ms"] is not None:
                self.firsts = (self.firsts + [info["first_ms"]])[-200:]
            on_done(info)

    def _keepwarm(self):
        while True:
            time.sleep(5)
            if self.a.keepwarm_s > 0 and time.monotonic() - self.last_use > self.a.keepwarm_s and self.q.empty():
                ev = threading.Event()
                self.submit("Okay.", lambda b: None, lambda i: ev.set())
                ev.wait(30)

    def health(self):
        f = sorted(self.firsts)
        return {"ok": True, "device": self.a.device, "voice": self.voice_id, "sr": self.sr,
                "uptime_s": round(time.monotonic() - self.t_start), "synths": self.synths,
                "idle_s": round(time.monotonic() - self.last_use, 1), "load_ms": self.load_ms, "warm_ms": self.warm_ms,
                "first_ms_p50": f[len(f) // 2] if f else None, "queue": self.q.qsize()}


def cap_wrap(eng, utt, text, rid, on_chunk, on_done, src="live", private=False):
    if is_eval(src):
        return on_chunk, on_done
    try:
        CAP.touch_live()
    except Exception:
        pass
    if not utt:
        utt = f"anon-{int(time.time() * 1000)}"
    keep = bytearray() if random.random() < SAMPLE_P else None

    def chunk(b):
        if keep is not None and len(keep) < 960000:
            keep.extend(b)
        on_chunk(b)

    def done(info):
        on_done(info)
        try:
            f = dict(text=text, rid=rid, voice_id=info.get("voice_id"), first_ms=info.get("first_ms"), gen_ms=info.get("gen_ms"),
                     samples=info.get("samples"), sr=eng.sr, error=info.get("error", ""), src=src, private=private,
                     anon=utt.startswith("anon-"))
            if keep:
                CAP.audio("tts", utt, bytes(keep), **f)
            else:
                CAP.event("tts", utt, **f)
        except Exception:
            pass
    return chunk, done


def build_app(eng):
    from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
    from fastapi.responses import StreamingResponse
    app = FastAPI()

    @app.get("/health")
    async def health():
        return eng.health()

    @app.post("/reload_voice")
    async def reload_voice():
        return await asyncio.get_running_loop().run_in_executor(None, eng.reload_voice)

    @app.post("/tts")
    async def tts(body: dict, request: Request):
        loop = asyncio.get_running_loop()
        aq = asyncio.Queue()
        txt = str(body.get("text", "")).strip() or "."
        ck, dn = cap_wrap(eng, request.headers.get("x-vl-utt") or body.get("utt"), txt, 0,
                          lambda b: loop.call_soon_threadsafe(aq.put_nowait, b),
                          lambda i: loop.call_soon_threadsafe(aq.put_nowait, None),
                          src=request.headers.get("x-vl-src", "live"), private=request.headers.get("x-vl-private") == "1")
        eng.submit(txt, ck, dn)

        async def gen():
            while True:
                b = await aq.get()
                if b is None:
                    return
                yield b
        return StreamingResponse(gen(), media_type="application/octet-stream", headers={"X-Sample-Rate": str(eng.sr)})

    @app.websocket("/ws")
    async def ws(sock: WebSocket):
        await sock.accept()
        loop = asyncio.get_running_loop()
        out = asyncio.Queue()
        stops = {}

        async def sender():
            while True:
                m = await out.get()
                if isinstance(m, bytes):
                    await sock.send_bytes(m)
                else:
                    await sock.send_text(json.dumps(m))
        st = asyncio.create_task(sender())
        try:
            while True:
                msg = json.loads(await sock.receive_text())
                op = msg.get("op", "tts")
                if op == "ping":
                    out.put_nowait({"op": "pong", "t": msg.get("t"), "health": eng.health()})
                elif op == "cancel":
                    ev = stops.get(msg.get("id"))
                    if ev:
                        ev.set()
                elif op == "tts":
                    rid = int(msg["id"])
                    ev = threading.Event()
                    stops[rid] = ev
                    hdr = struct.pack("<I", rid & 0xFFFFFFFF)

                    def done(i, rid=rid):
                        stops.pop(rid, None)
                        loop.call_soon_threadsafe(out.put_nowait, {"id": rid, "done": True, **i})
                    txt = str(msg.get("text", "")).strip() or "."
                    ck, dn = cap_wrap(eng, msg.get("utt"), txt, rid,
                                      lambda b, hdr=hdr: loop.call_soon_threadsafe(out.put_nowait, hdr + b), done,
                                      src=str(msg.get("src", "live")), private=bool(msg.get("private")))
                    eng.submit(txt, ck, dn, ev)
        except WebSocketDisconnect:
            pass
        finally:
            for ev in stops.values():
                ev.set()
            st.cancel()
    return app


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=8098)
    p.add_argument("--weights", required=True, help="folder with model.safetensors + tokenizer.json")
    p.add_argument("--voice", required=True, help="voice state .safetensors (or a .wav)")
    p.add_argument("--device", default="cpu", help="cpu or cuda")
    p.add_argument("--threads", type=int, default=4)
    p.add_argument("--champion", default=CHAMPION, help="champion voice file (V8); read at start and on POST /reload_voice")
    p.add_argument("--keepwarm-s", type=float, default=60.0, help="synthesize a short word after this much idle (0 = off)")
    a = p.parse_args()
    eng = Engine(a)
    import uvicorn
    uvicorn.run(build_app(eng), host=a.host, port=a.port, log_level="warning", ws_ping_interval=10, ws_ping_timeout=20)


if __name__ == "__main__":
    main()
