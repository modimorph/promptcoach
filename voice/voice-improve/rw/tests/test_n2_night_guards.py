import datetime as dt
import json
import os
import sys
import time

from rw import common as C
from rw import cycle, judge as J, teacher_voice as TV
from rw.tests.test_v6_2 import FakeSession, items


def _hooks(order, teacher=None, judge=None, ev_status="SKIPPED: no adapter"):
    def data(st):
        st.dir.mkdir(parents=True, exist_ok=True)
        (st.dir / "train_rows.jsonl").write_text("")
        order.append("data")
        return {"coach": 0, "voice": 0, "synthetic": 0, "total": 0}

    def boom(*a):
        raise RuntimeError("writer did not start in 10 min")
    return {"data": data, "teacher": teacher or boom,
            "train": lambda st, rows: (order.append("train"), {"status": "SKIPPED: deadline"})[1],
            "evalgen": lambda st, tr: (order.append("evalgen"), {"status": ev_status})[1],
            "judge": judge or boom}


def test_teacher_and_judge_errors_are_clean_skips_and_decision_is_written(tmp_path):
    order = []
    r = cycle.run(2, None, tmp_path, date="20261123", hooks=_hooks(order))
    assert order == ["data", "train", "evalgen"]
    assert (tmp_path / "rw" / "20261123" / "teacher.json").exists()
    t = json.loads((tmp_path / "rw" / "20261123" / "teacher.json").read_text())
    j = json.loads((tmp_path / "rw" / "20261123" / "judge.json").read_text())
    assert t["status"] == "SKIPPED: error RuntimeError" and j["status"] == "SKIPPED: error RuntimeError"
    dec = json.loads((tmp_path / "decisions" / "20261123-rw.json").read_text())
    assert r["verdict"] == dec["verdict"] == "no_candidate" and dec["promote_enabled"] is False


def test_live_fresh_reads_flag_age(tmp_path):
    f = tmp_path / "live.flag"
    assert C.live_fresh(flag=str(f)) is False
    f.write_text("")
    assert C.live_fresh(flag=str(f)) is True
    old = time.time() - 900
    os.utime(f, (old, old))
    assert C.live_fresh(flag=str(f)) is False
    assert C.live_fresh(flag="") is False


def test_judge_stops_on_live_and_leaves_the_session(tmp_path):
    its = items(5)
    calls, fs = [], FakeSession()
    flags = iter([False, False, True, True, True])
    r = J.run(C.Steps(tmp_path, "d"), its, {i["id"]: "we should ship it" for i in its},
              lambda s, u: calls.append(1) or "KEPT", fs, stop=lambda: next(flags))
    assert r["status"] == "SKIPPED: live" and r["k"] == 2 and len(calls) == 2
    assert fs.entered == fs.exited == 1 and "judge_meaning_kept" not in r


def test_teacher_stops_on_live_keeps_rows_so_far(tmp_path):
    cs = [{"input": f"so um we should ship it number {i}", "prev": "", "utt": f"u{i}", "session": "s", "hash": f"h{i}"} for i in range(4)]
    flags = iter([False, True, True, True])
    r = TV.run(C.Steps(tmp_path, "e"), cs, lambda s, u: "We should ship it number 0.", None, "S", stop=lambda: next(flags))
    assert r["status"] == "SKIPPED: live" and r["asked"] == 1


def test_effective_deadline_takes_the_earlier():
    tz = dt.timezone(dt.timedelta(hours=3))
    arg = dt.datetime(2026, 11, 23, 23, 30, tzinfo=tz)
    assert C.effective_deadline(arg, "2026-11-23T20:30:00+03:00").hour == 20
    assert C.effective_deadline(arg, "") == arg
    assert C.effective_deadline(None, "2026-11-23T20:30:00+03:00").hour == 20
    assert C.effective_deadline(arg, "garbage") == arg


def test_judge_not_started_with_little_time_left(tmp_path, monkeypatch):
    monkeypatch.setattr(TV, "real_writer", lambda: (_ for _ in ()).throw(AssertionError("writer must not start")))
    steps = C.Steps(tmp_path, "f")
    steps.dir.mkdir(parents=True)
    monkeypatch.setattr(J, "load_outputs", lambda p, its: {its[0]["id"]: "x"})
    r = cycle._judge_step(steps, {"status": "ok"}, time.time() + 60, smoke=True)
    assert r["status"] == "SKIPPED: deadline"


def test_judge_not_started_while_live(tmp_path, monkeypatch):
    f = tmp_path / "live.flag"
    f.write_text("")
    monkeypatch.setenv("VI_LIVE_FLAG", str(f))
    monkeypatch.setattr(TV, "real_writer", lambda: (_ for _ in ()).throw(AssertionError("writer must not start")))
    steps = C.Steps(tmp_path, "g")
    steps.dir.mkdir(parents=True)
    (steps.dir / J.OUTPUTS).write_text("")
    monkeypatch.setattr(J, "load_outputs", lambda p, its: {its[0]["id"]: "x"})
    r = cycle._judge_step(steps, {"status": "ok"}, None, smoke=True)
    assert r["status"] == "SKIPPED: live"


from rw import writer_guard as WG  # noqa: E402


class FakeWriter:
    def __init__(self, started):
        self.started, self.entered, self.exited = started, 0, 0

    def __enter__(self):
        self.entered += 1
        return self

    def __exit__(self, *a):
        self.exited += 1


class FakeProc:
    def __init__(self, argv):
        self.argv, self.terminated = argv, False

    def poll(self):
        return None

    def terminate(self):
        self.terminated = True

    def wait(self, t):
        return 0


def test_guard_spawned_only_for_a_writer_we_started(tmp_path):
    procs = []
    for started in (True, False):
        w = FakeWriter(started)
        gs = cycle.GuardedSession(lambda: w, tmp_path, ["stop-writer"], flag=str(tmp_path / "live.flag"),
                                  popen=lambda argv: procs.append(FakeProc(argv)) or procs[-1])
        with gs():
            pass
        assert w.entered == w.exited == 1
    assert len(procs) == 1 and procs[0].terminated and procs[0].argv[-1] == "stop-writer"
    assert "--parent" in procs[0].argv


def test_guard_loop_stops_writer_on_fresh_flag(tmp_path):
    flag, marker, out = tmp_path / "live.flag", tmp_path / "m", tmp_path / "stopped"
    flag.write_text("")
    r = WG.loop(str(flag), 120, marker, os.getpid(), [sys.executable, "-c", f"open({str(out)!r}, 'w').write('1')"], poll_s=0.01, max_s=5)
    assert r == "live: writer stopped" and marker.exists() and out.exists()


def test_guard_loop_exits_when_parent_gone_and_ignores_old_flag(tmp_path):
    flag = tmp_path / "live.flag"
    flag.write_text("")
    old = time.time() - 900
    os.utime(flag, (old, old))
    assert WG.loop(str(flag), 120, tmp_path / "m", 999999, ["true"], poll_s=0.01, max_s=2) == "parent gone"
    assert WG.loop(str(flag), 120, tmp_path / "m", os.getpid(), ["true"], poll_s=0.01, max_s=0.1) == "max time"
    assert not (tmp_path / "m").exists()


def test_judge_ask_error_under_live_stop_is_not_a_verdict(tmp_path):
    its = items(4)
    state = {"n": 0}

    def ask(s, u):
        state["n"] += 1
        if state["n"] == 2:
            raise ConnectionResetError("writer stopped by guard")
        return "KEPT"
    flags = iter([False, False, True, True, True, True])
    r = J.run(C.Steps(tmp_path, "h"), its, {i["id"]: "x" for i in its}, ask, None, stop=lambda: next(flags))
    assert r["status"] == "SKIPPED: live" and r["k"] == 1 and r["kept"] == 1


def test_teacher_writer_error_is_not_cached(tmp_path):
    cs = [{"input": f"so um we should ship it number {i}", "prev": "", "utt": f"u{i}", "session": "s", "hash": f"h{i}"} for i in range(2)]

    def ask(s, u):
        raise ConnectionError("down")
    steps = C.Steps(tmp_path, "i")
    r = TV.run(steps, cs, ask, None, "S")
    assert r["dropped"]["error"] == 2 and not (steps.dir / TV.CACHE).read_text().strip()


from rw import data as D  # noqa: E402


def test_voice_rows_fallback_reads_system_python_output(tmp_path):
    class R:
        returncode = 0
        stdout = '{"utt": "u1", "src": "stream", "rw": {"input": "so um ship it"}}\nnot json\n{"utt": "u2"}\n'
    py = tmp_path / "python3"
    py.write_text("")
    rows = D.read_voice_joined_sys(tmp_path, "ModuleNotFoundError", py=str(py), run=lambda *a, **k: R())
    assert [r["utt"] for r in rows] == ["u1", "u2"]
    assert D.read_voice_joined_sys(tmp_path, "x", py=str(tmp_path / "missing")) == []


def test_voice_read_import_failure_uses_fallback(tmp_path, monkeypatch):
    (tmp_path / "utt").mkdir()
    (tmp_path / "utt" / "2026-11-22.jsonl.vi").write_text("sealed")
    monkeypatch.setitem(sys.modules, "vi_crypto", None)
    seen = []
    monkeypatch.setattr(D, "read_voice_joined_sys", lambda root, why="": seen.append(why) or [{"utt": "u"}])
    assert D.read_voice_joined(tmp_path) == [{"utt": "u"}] and seen and seen[0]
