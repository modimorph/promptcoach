import datetime as dt
import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
POWER = HERE.parent
sys.path.insert(0, str(POWER))
sys.path.insert(0, str(POWER.parent / "queue"))
import after_run  # noqa: E402
import checks as C  # noqa: E402
import overrun  # noqa: E402
import run as qrun  # noqa: E402
import tg_send  # noqa: E402

TZ = dt.timezone(dt.timedelta(hours=3))
NOW = dt.datetime(2026, 11, 23, 0, 40, tzinfo=TZ)


def cfg(enabled=True):
    c = qrun.load_config(str(POWER.parent / "config.toml"))
    c["shutdown"]["enabled"] = enabled
    return c


PCFG = C.load_pcfg()


def iso(t):
    return t.isoformat()


def good_win():
    old = NOW - dt.timedelta(hours=3)
    return {
        "tasks_running": ["voice-live-asr", "voice-live-rw", "cluster-coach-proxy", "cluster-coach-slot-b", "voice-improve-nightly"],
        "procs": [{"name": "sshd.exe", "pid": 1, "ppid": 0, "short": "sshd.exe", "started": iso(old)},
                  {"name": "python.exe", "pid": 2, "ppid": 1, "short": "python.exe rw_proxy.py", "started": iso(old)},
                  {"name": "llama-server.exe", "pid": 3, "ppid": 1, "short": "llama-server.exe Qwen3.5-4B-Q4_K_M.gguf", "started": iso(old)}],
        "ssh_children": [{"name": "powershell.exe", "pid": 9, "started": iso(old)}],
        "gpu": "13091, 0", "console_user": "ghozt\\owners", "logonui": 0, "ssh_accepts_10m": 0, "ssh_log": "ok",
    }


def ctx(**over):
    x = {"cfg": cfg(), "pcfg": PCFG, "state": {"overrun": {"entered": True, "at": "2026-11-22T23:40:00+03:00"}}, "now": NOW,
         "win": good_win(), "tmux": {"sessions": []}, "wsl": {"procs": [{"pid": 5, "short": "pc/vl_tts_server.py"}]},
         "live": (False, "no live signal"), "idle": {"ts": iso(NOW - dt.timedelta(seconds=30)), "idle_s": 3600}}
    x.update(over)
    return x


def test_all_pass_baseline():
    res = C.run_all(ctx())
    assert all(r["ok"] for r in res), [r for r in res if not r["ok"]]
    assert len(res) == 8


def _only_fail(x, n):
    res = C.run_all(x)
    bad = [i + 1 for i, r in enumerate(res) if not r["ok"]]
    assert bad == [n], res


def test_c1_disabled():
    _only_fail(ctx(cfg=cfg(enabled=False)), 1)


def test_c1_no_approver():
    c = cfg()
    c["shutdown"]["approved_by"] = " "
    _only_fail(ctx(cfg=c), 1)


def test_c2_no_overrun():
    _only_fail(ctx(state={"done": {}}), 2)


def test_c3_time_outside():
    x = ctx(now=NOW.replace(hour=9, minute=0))
    res = C.run_all(x)
    assert not res[2]["ok"]


def test_c2_c3_before_window_end():
    res = C.run_all(ctx(now=NOW.replace(day=22, hour=23, minute=45)))
    assert not res[1]["ok"] and not res[2]["ok"]


def test_c4_live_use():
    _only_fail(ctx(live=(True, "flag file 300s old")), 4)


def test_c5_gpu_extra():
    w = good_win()
    w["gpu"] = "16000, 90"
    _only_fail(ctx(win=w), 5)


def test_c5_unknown_win_process():
    w = good_win()
    w["procs"].append({"name": "python.exe", "pid": 7, "ppid": 1, "short": "python.exe train_lora.py", "started": iso(NOW)})
    _only_fail(ctx(win=w), 5)


def test_c5_unknown_wsl_process():
    _only_fail(ctx(wsl={"procs": [{"pid": 8, "short": "oldproj/bench.py"}]}), 5)


def test_c6_tmux_session():
    _only_fail(ctx(tmux={"sessions": ["oldproj-train"]}), 6)


def test_c6_tmux_unreadable():
    _only_fail(ctx(tmux={"error": "tmux ls rc=2"}), 6)


def test_c7_other_task():
    w = good_win()
    w["tasks_running"].append("cluster-coach-nightly")
    _only_fail(ctx(win=w), 7)


def test_c8_new_ssh_command():
    w = good_win()
    w["ssh_children"].append({"name": "powershell.exe", "pid": 11, "started": iso(NOW - dt.timedelta(minutes=3))})
    _only_fail(ctx(win=w), 8)


def test_c8_new_sshd_and_login():
    w = good_win()
    w["ssh_accepts_10m"] = 1
    _only_fail(ctx(win=w), 8)


def test_c8_console_active():
    _only_fail(ctx(idle={"ts": iso(NOW), "idle_s": 60}), 8)


def test_c8_console_unlocked_no_idle_data():
    _only_fail(ctx(idle={}), 8)


def test_c8_console_locked_no_idle_data_passes():
    w = good_win()
    w["logonui"] = 1
    assert C.c8_no_user(ctx(win=w, idle={}))[0]


def test_unreadable_windows_facts_fail_closed():
    res = C.run_all(ctx(win={"error": "win_facts: TimeoutExpired"}))
    assert [r["ok"] for r in res][4:] == [False, True, False, False]


def test_ps_iso_with_7_digits():
    assert abs(C._age_s("2026-11-23T00:39:00.1234567+03:00", NOW) - 60) < 1


class Rec:
    def __init__(self):
        self.shut, self.msgs = [], []

    def sender(self, text, dry=False):
        self.msgs.append((text, dry))
        return True, "stub"

    def shutfn(self, cmd):
        self.shut.append(cmd)
        return 0


def act(x, dry, tg=False):
    r = Rec()
    out = after_run.decide_and_act(x["cfg"], PCFG, x["state"], x, dry, tg, lambda m: None, sender=r.sender, shut=r.shutfn)
    return r, out


def test_all_pass_non_dry_calls_shutdown_once():
    r, out = act(ctx(), dry=False)
    assert len(r.shut) == 1
    cmd = r.shut[0]
    assert cmd[1:5] == ["/s", "/t", "300", "/c"] and "/f" not in cmd and cmd[-1] == "voice-improve done. Cancel: shutdown /a"
    assert "Shutting down in 5 min" in r.msgs[0][0]


def test_all_pass_dry_never_calls_shutdown():
    r, out = act(ctx(), dry=True)
    assert r.shut == [] and out["action"] == "would_shutdown"
    assert r.msgs and r.msgs[0][1] is True


def test_any_fail_no_shutdown_and_message_names_check():
    r, out = act(ctx(tmux={"sessions": ["oldproj-x"]}), dry=False)
    assert r.shut == [] and "6 no tmux job" in r.msgs[0][0]


def test_disabled_never_shuts_down():
    r, _ = act(ctx(cfg=cfg(enabled=False)), dry=False)
    assert r.shut == []


def test_normal_night_silent():
    r, out = act(ctx(state={}), dry=False)
    assert r.shut == [] and r.msgs == [] and out["action"] == "no_shutdown"


def test_real_config_is_disabled():
    assert qrun.load_config(str(POWER.parent / "config.toml"))["shutdown"]["enabled"] is False


def test_overrun_decision_and_hard_stop():
    c = cfg()
    c["window"]["overrun_allowed"] = True
    now = NOW.replace(day=22, hour=23, minute=40)
    d = overrun.decide(c, {"done": {}}, now, {"asr": {"steps_done": 100, "steps_total": 400, "sec_per_step": 6, "eval_s": 120}})
    assert d["action"] == "overrun" and d["deadline"].startswith("2026-11-23T02:00")
    assert "needs about 32 min more" in d["msg"] and "shutdown /a" in d["msg"]


def test_overrun_not_allowed_stops_at_end():
    c = cfg()
    c["window"]["overrun_allowed"] = False
    now = NOW.replace(day=22, hour=23, minute=40)
    d = overrun.decide(c, {"done": {}}, now, {"asr": {"est_s": 3600}})
    assert d["action"] == "stop_at_end" and d["deadline"].endswith("23:50+03:00")


def test_no_overrun_when_done_in_time():
    now = NOW.replace(day=22, hour=23, minute=40)
    assert overrun.decide(cfg(), {"done": {}}, now, {"asr": {"est_s": 300}})["action"] == "none"


@pytest.fixture
def stub_api():
    seen = []

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append((self.path, body))
            ok = "bad" not in body["text"]
            self.send_response(200 if ok else 400)
            self.end_headers()
            self.wfile.write(json.dumps({"ok": True, "result": {"message_id": 77}} if ok else
                                        {"ok": False, "description": "Bad Request: chat not found"}).encode())

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}", seen
    srv.shutdown()


def test_tg_send_ok_and_no_leak(tmp_path, monkeypatch, stub_api, capsys):
    base, seen = stub_api
    tok = "123456:SECRET-TOKEN-xyz"
    f = tmp_path / "tok"
    f.write_text(tok)
    os.chmod(f, 0o600)
    monkeypatch.setenv("VI_TG_TOKEN_FILE", str(f))
    monkeypatch.setenv("VI_TG_API", base)
    tgt = {"chat_id": -100, "message_thread_id": 40}
    ok, info = tg_send.send("voice-improve test, no action", target=tgt)
    assert ok and "message_id 77" in info and tok not in info
    assert seen[0][1]["message_thread_id"] == 40
    ok, info = tg_send.send("bad one", target=tgt)
    assert not ok and tok not in info
    assert tok not in capsys.readouterr().out


def test_tg_send_refuses_open_token_file(tmp_path, monkeypatch):
    f = tmp_path / "tok"
    f.write_text("1:abc")
    os.chmod(f, 0o644)
    monkeypatch.setenv("VI_TG_TOKEN_FILE", str(f))
    ok, info = tg_send.send("x", target={"chat_id": 1, "message_thread_id": 2})
    assert not ok and "mode 600" in info and "1:abc" not in info


def test_tg_dry_run_sends_nothing(monkeypatch):
    monkeypatch.setenv("VI_TG_API", "http://127.0.0.1:9")
    ok, info = tg_send.send("x", dry=True, target={"chat_id": 1, "message_thread_id": 2})
    assert ok and info.startswith("DRY-RUN")


def test_supervised_needs_confirmation(monkeypatch, tmp_path):
    called = []
    monkeypatch.setattr(after_run, "shutdown_now", lambda cmd: called.append(cmd) or 0)
    monkeypatch.setattr(after_run.C, "gather", lambda *a, **k: ctx())
    monkeypatch.setattr(after_run, "LOGDIR", tmp_path)
    monkeypatch.delenv("VI_SUPERVISED_CONFIRM", raising=False)
    monkeypatch.setattr("sys.stdin", __import__("io").StringIO("no\n"))
    assert after_run.main(["--supervised"]) == 1 and called == []
    monkeypatch.setenv("VI_SUPERVISED_CONFIRM", "SHUTDOWN")
    after_run.main(["--supervised"])
    assert len(called) == 1 and called[0][2:4] == ["/t", "600"] and "/f" not in called[0]


def test_fake_flags_need_dry_run():
    with pytest.raises(SystemExit):
        after_run.main(["--fake-overrun"])


def _live_ctx(tmp_path, age_s):
    import os
    import time
    flag = tmp_path / "live.flag"
    if age_s is not None:
        flag.write_text("")
        t = time.time() - age_s
        os.utime(flag, (t, t))
    c = cfg()
    c["live"] = {"flag_file": str(flag)}
    return C.gather(c, PCFG, {}, now=NOW, probes={"win": good_win, "tmux": lambda: {"sessions": []}, "wsl": lambda: {"procs": []}})


def test_c4_nightly_tts_eval_does_not_block(tmp_path, monkeypatch):
    monkeypatch.setattr(C.qrun, "_get_json", lambda url, timeout=3: [{"is_processing": True}] if "slots" in url else {"idle_s": 1})
    assert C.c4_no_live(_live_ctx(tmp_path, None))[0]
    assert C.c4_no_live(_live_ctx(tmp_path, 3600))[0]


def test_c4_live_request_in_last_15_min_blocks(tmp_path):
    ok, why = C.c4_no_live(_live_ctx(tmp_path, 600))
    assert not ok and "live.flag" in why
    assert not C.c4_no_live(_live_ctx(tmp_path, 880))[0]
    assert C.c4_no_live(_live_ctx(tmp_path, 920))[0]
