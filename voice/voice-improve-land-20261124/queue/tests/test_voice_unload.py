import os
import socket
import threading
import time

import pytest

import run as R
import voice_unload as VU


class FakePC:
    def __init__(self, up_after=0):
        self.calls, self.rw, self.asr, self.up_after = [], True, True, up_after

    def stop_rw(self):
        self.calls.append("stop_rw"); self.rw = False; return 0, ""

    def stop_asr(self):
        self.calls.append("stop_asr"); self.asr = False; return 0, "asr pids stopped 2"

    def start_rw(self):
        self.calls.append("start_rw"); self.t = time.time(); return 0, ""

    def start_asr(self):
        self.calls.append("start_asr"); self.t = time.time(); return 0, ""

    def stop_writer(self):
        self.calls.append("stop_writer"); return 0, ""

    def rw_up(self):
        if not self.rw and "start_rw" in self.calls and time.time() - self.t >= self.up_after:
            self.rw = True
        return self.rw

    def asr_up(self):
        if not self.asr and "start_asr" in self.calls and time.time() - self.t >= self.up_after:
            self.asr = True
        return self.asr

    def gpu_mb(self):
        return 14000 if self.rw else 5000


def mkvu(tmp_path, enabled=True, flag_age_s=3600):
    flag = tmp_path / "live.flag"
    flag.write_text("")
    t = time.time() - flag_age_s
    os.utime(flag, (t, t))
    return dict(VU.DEFAULTS, enabled=enabled, flag_file=str(flag), state_file=str(tmp_path / "vu.json"),
                log_file=str(tmp_path / "vu.log"), _config="x", reload_by="23:59")


def test_disabled_does_nothing(tmp_path):
    pc = FakePC()
    assert VU.unload(mkvu(tmp_path, enabled=False), pc, spawn_guard=False) == "disabled" and pc.calls == []


def test_never_unloads_when_flag_fresher_than_30_min(tmp_path):
    pc = FakePC()
    assert VU.unload(mkvu(tmp_path, flag_age_s=29 * 60), pc, spawn_guard=False) == "skipped: live" and pc.calls == []


def test_unload_then_reload_round_trip(tmp_path):
    vu, pc = mkvu(tmp_path), FakePC()
    assert VU.unload(vu, pc, spawn_guard=False) == "unloaded"
    assert pc.calls == ["stop_rw", "stop_asr"] and VU.read_state(vu)["unloaded"] is True
    assert VU.unload(vu, pc, spawn_guard=False) == "already unloaded"
    assert VU.reload(vu, pc, reason="end", sleep=lambda s: None) == "reloaded"
    st = VU.read_state(vu)
    assert st["unloaded"] is False and st["rw_ok"] and st["asr_ok"] and "reload_s" in st
    assert VU.reload(vu, pc, sleep=lambda s: None) == "not unloaded"


def test_reload_timeout_keeps_state_unloaded(tmp_path):
    vu, pc = mkvu(tmp_path), FakePC(up_after=999)
    VU.unload(vu, pc, spawn_guard=False)
    assert VU.reload(vu, pc, timeout_s=0.2, sleep=lambda s: time.sleep(0.05)) == "reload incomplete"
    assert VU.read_state(vu)["unloaded"] is True


def test_guard_emergency_on_fresh_flag_stops_writer_and_reloads(tmp_path):
    vu, pc = mkvu(tmp_path), FakePC()
    VU.unload(vu, pc, spawn_guard=False)
    os.utime(vu["flag_file"], None)
    assert VU.guard(vu, pc, poll_s=0.01, max_s=5, bind=False) == "reloaded"
    assert "stop_writer" in pc.calls and pc.calls.index("stop_writer") < pc.calls.index("start_asr")
    st = VU.read_state(vu)
    assert st["unloaded"] is False and st["reload_reason"].startswith("emergency") and st["emergency_reload_at"]
    assert VU.unload(vu, pc, spawn_guard=False).startswith("skipped: emergency")


def test_guard_doorbell_connection_triggers_reload(tmp_path, monkeypatch):
    vu, pc = mkvu(tmp_path), FakePC()
    VU.unload(vu, pc, spawn_guard=False)
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    monkeypatch.setattr(VU, "ASR_PORT", port)
    out = {}
    th = threading.Thread(target=lambda: out.setdefault("r", VU.guard(vu, pc, poll_s=0.05, max_s=10)))
    th.start()
    def _send(data: bytes) -> bool:
        try:
            c = socket.create_connection(("127.0.0.1", port), timeout=1)
            if data:
                c.sendall(data)
            time.sleep(0.1)
            c.close()
            return True
        except OSError:
            return False
    for _ in range(50):
        if _send(b""):
            break
        time.sleep(0.05)
    assert _send(b"GET /health HTTP/1.1\r\n\r\n")
    time.sleep(0.5)
    assert th.is_alive() and VU.read_state(vu)["unloaded"] is True
    assert _send(b"POST /v1/audio/transcriptions HTTP/1.1\r\n\r\n")
    th.join(10)
    assert out["r"] == "reloaded" and VU.read_state(vu)["reload_reason"] == "emergency: voice request while unloaded"
    assert time.time() - os.path.getmtime(vu["flag_file"]) < 10


def test_guard_exits_when_queue_reloads(tmp_path):
    vu, pc = mkvu(tmp_path), FakePC()
    VU.unload(vu, pc, spawn_guard=False)
    st = VU.read_state(vu); st["reloading"] = True; VU.write_state(vu, st)
    assert VU.guard(vu, pc, poll_s=0.01, max_s=2, bind=False) == "reloaded elsewhere" and "stop_writer" not in pc.calls


def test_queue_hooks_dry_run_and_disabled(tmp_path):
    cfg = {"live": {"flag_file": str(tmp_path / "f")}, "voice_unload": {"enabled": False, "stages": ["rw_cycle"]}}
    log = []
    R.voice_unload_before(cfg, "rw_cycle", False, log.append)
    assert log == []
    cfg["voice_unload"].update(enabled=True, state_file=str(tmp_path / "vu.json"), log_file=str(tmp_path / "l"))
    R.voice_unload_before(cfg, "rw_cycle", True, log.append)
    R.voice_unload_before(cfg, "voice_extras", True, log.append)
    R.voice_reload(cfg, True, log.append, "end")
    assert len(log) == 2 and "would unload before rw_cycle" in log[0] and "would reload" in log[1]


def test_configs_have_voice_unload_and_reload_stage():
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    for f in ("config.toml", "config.merged.toml"):
        c = R.load_config(str(root / f))
        assert "enabled" in c["voice_unload"] and c["voice_unload"]["quiet_min"] >= 30
        names = [s["name"] for s in c["stage"]]
        assert "voice_reload" in names and names.index("voice_reload") < names.index("wait_wrap")
        assert names.index("voice_reload") > names.index("coach_asr_gate")


def test_hm_today_rolls_to_tomorrow_only_when_over_6h_past():
    import datetime as dt
    now = dt.datetime(2026, 11, 23, 22, 0)
    assert dt.datetime.fromtimestamp(VU.hm_today("06:40", now)) == dt.datetime(2026, 11, 24, 6, 40)
    assert dt.datetime.fromtimestamp(VU.hm_today("23:25", now)) == dt.datetime(2026, 11, 23, 23, 25)
    assert dt.datetime.fromtimestamp(VU.hm_today("10:40", dt.datetime(2026, 11, 23, 21, 20))) == dt.datetime(2026, 11, 24, 10, 40)
    late = dt.datetime(2026, 11, 23, 23, 26)
    assert dt.datetime.fromtimestamp(VU.hm_today("23:25", late)) == dt.datetime(2026, 11, 23, 23, 25)


KEEPWARM = (b"POST /v1/audio/transcriptions HTTP/1.1\r\nHost: 127.0.0.1:8790\r\nUser-Agent: curl/8.7.1\r\nAccept: */*\r\n"
            b"X-VL-Src: eval\r\nContent-Length: 300\r\nContent-Type: multipart/form-data; boundary=------------abc\r\n"
            b"Expect: 100-continue\r\n\r\n")
DICTATION = KEEPWARM.replace(b"X-VL-Src: eval\r\n", b"")


class FakeConn:
    def __init__(self, *chunks):
        self.chunks, self.closed = list(chunks), False

    def settimeout(self, t):
        pass

    def recv(self, n):
        return self.chunks.pop(0)[:n] if self.chunks else b""

    def close(self):
        self.closed = True


def test_keepwarm_bytes_do_not_ring():
    c = FakeConn(KEEPWARM)
    assert VU.is_voice_request(c) is False and c.closed
    assert VU.is_voice_request(FakeConn(KEEPWARM.replace(b"X-VL-Src: eval", b"x-vl-src:   EVAL"))) is False
    assert VU.is_voice_request(FakeConn(KEEPWARM[:40], KEEPWARM[40:])) is False


def test_post_without_header_rings_and_others_do_not():
    assert VU.is_voice_request(FakeConn(DICTATION)) is True
    assert VU.is_voice_request(FakeConn(DICTATION.replace(b"X-VL-Src: eval", b"X-VL-Src: live"))) is True
    assert VU.is_voice_request(FakeConn(b"GET /health HTTP/1.1\r\n\r\n")) is False
    assert VU.is_voice_request(FakeConn()) is False


def test_asr_port_from_env():
    import subprocess, sys
    r = subprocess.run([sys.executable, "-c", "import voice_unload as V; print(V.ASR_PORT)"], cwd=os.path.dirname(VU.__file__),
                       env=dict(os.environ, VI_ASR_PORT="28790"), capture_output=True, text=True)
    assert r.stdout.strip() == "28790"


def test_guard_ignores_keepwarm_then_rings_on_dictation(tmp_path, monkeypatch):
    vu, pc = mkvu(tmp_path), FakePC()
    VU.unload(vu, pc, spawn_guard=False)
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    monkeypatch.setattr(VU, "ASR_PORT", port)
    out = {}
    th = threading.Thread(target=lambda: out.setdefault("r", VU.guard(vu, pc, poll_s=0.05, max_s=10)))
    th.start()
    def _send(data):
        try:
            c = socket.create_connection(("127.0.0.1", port), timeout=1)
            c.sendall(data); time.sleep(0.1); c.close()
            return True
        except OSError:
            return False
    for _ in range(50):
        if _send(KEEPWARM):
            break
        time.sleep(0.05)
    time.sleep(0.5)
    assert th.is_alive() and VU.read_state(vu)["unloaded"] is True
    assert _send(DICTATION)
    th.join(10)
    assert out["r"] == "reloaded" and VU.read_state(vu)["reload_reason"] == "emergency: voice request while unloaded"
