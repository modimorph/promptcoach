import json
import os
import pathlib
import threading
import time
import urllib.request

PC_TTS_URL = os.environ.get("VOICE_LIVE_TTS_URL", "ws://100.100.0.10:8098/ws")


def _line(state):
    print(f"[models] {state['label']}", flush=True)


def check_rewriter(url, timeout=1.5):
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/models", timeout=timeout) as r:
            r.read()
        return {"ok": True, "ms": round((time.perf_counter() - t0) * 1e3), "url": url}
    except Exception as e:
        return {"ok": False, "ms": round((time.perf_counter() - t0) * 1e3), "url": url, "error": type(e).__name__}


def _load_mac_pocket(a):
    import torch
    torch.set_num_threads(getattr(a, "threads", 4))
    from pocket_tts import TTSModel
    import live
    tts = TTSModel.load_model(config=live.HOME / "pocket/config.yaml")
    voice = tts.get_state_for_audio_prompt(live.resolve_voice(a.voice))
    list(tts.generate_audio_stream(voice, "Ready."))
    return tts, voice


def load_tts(a, on_event=None):
    mode = getattr(a, "tts", None) or os.environ.get("VOICE_LIVE_TTS", "pc")
    fallback = getattr(a, "tts_fallback", None) or os.environ.get("VOICE_LIVE_TTS_FALLBACK", "none")
    t0 = time.perf_counter()
    state = {"tts": mode, "tts_url": None, "pc_ok": None, "rtt_ms": None, "server": None, "label": "", "t": time.time()}
    if mode == "mac":
        tts, voice = _load_mac_pocket(a)
        state.update(label="Mac TTS (flag --tts mac; the user's rule says PC)", pc_ok=None, load_ms=round((time.perf_counter() - t0) * 1e3))
        _line(state)
        return tts, voice, tts.sample_rate, state
    from tts_remote import RemoteTTS
    tts = RemoteTTS(url=getattr(a, "tts_url", None) or PC_TTS_URL, on_event=on_event)
    state["tts_url"] = tts.url
    try:
        h = tts.health(timeout=2.0)
        rtt = tts.ping(timeout=2.0)
        want = pathlib.Path(str(a.voice)).name
        state.update(pc_ok=True, rtt_ms=round(rtt), server=h)
        warn = "" if h.get("voice") == want else f"  VOICE MISMATCH: PC has {h.get('voice')}, voice.conf says {want}"
        state["label"] = f"PC models warm (TTS {h.get('device')}, ping {round(rtt)} ms, server first audio p50 {h.get('first_ms_p50')} ms){warn}"
    except Exception as e:
        state.update(pc_ok=False, error=f"{type(e).__name__}: {str(e)[:80]}")
        if fallback == "mac":
            tts.close()
            tts, voice = _load_mac_pocket(a)
            state.update(tts="mac-fallback", label=f"PC down: fallback to Mac TTS ({state['error']})")
            _line(state)
            state["load_ms"] = round((time.perf_counter() - t0) * 1e3)
            return tts, voice, tts.sample_rate, state
        state["label"] = f"PC down: no voice until the PC TTS answers (retrying every 5 s). {state['error']}"
    state["load_ms"] = round((time.perf_counter() - t0) * 1e3)
    _line(state)
    if not state["pc_ok"]:
        threading.Thread(target=_watch_recover, args=(tts, state), daemon=True).start()
    return tts, tts.get_state_for_audio_prompt(a.voice), tts.sample_rate, state


def _watch_recover(tts, state):
    while state.get("pc_ok") is False:
        time.sleep(5)
        try:
            tts.ping(timeout=2.0)
            state.update(pc_ok=True, label="PC models warm (recovered)")
            _line(state)
        except Exception:
            pass


def live_state(pipe):
    st = dict(getattr(pipe, "host_state", None) or {})
    tts = getattr(pipe, "tts", None)
    if hasattr(tts, "state"):
        st["link"] = tts.state
        r = list(getattr(tts, "rtt_ms", []))[-5:]
        st["rtt_ms_last"] = round(sorted(r)[len(r) // 2]) if r else None
        if tts.state != "warm" and st.get("pc_ok"):
            st["label"] = "PC link lost: reconnecting"
        elif tts.state == "warm" and st.get("pc_ok") is False:
            st.update(pc_ok=True, label="PC models warm (recovered)")
    st.pop("server", None)
    return st


def standby_wait(pipe):
    import sys
    import live
    print("[standby] ready", flush=True)
    line = sys.stdin.readline()
    if not line.startswith("go"):
        raise SystemExit(0)
    d = line[2:].strip()
    if d and getattr(pipe, "rec", None) is not None:
        old = pipe.rec.d
        pipe.a.session_dir = d
        pipe.rec.d = pathlib.Path(d)
        pipe.rec.d.mkdir(parents=True, exist_ok=True)
        try:
            old.rmdir()
        except OSError:
            pass
    pipe.stats.t0 = live.now()
    print(f"[standby] go -> {d}", flush=True)
