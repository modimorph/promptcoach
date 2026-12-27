import datetime as dt
import json
import os
from pathlib import Path

import pytest

from coachlab import guard as G
from coachlab import nightly as N

TZ = dt.timezone(dt.timedelta(hours=3))
GG_PATH = Path.home() / "cluster" / "harness" / "gpuguard.py"


def T(h, m=0, day=19):
    return dt.datetime(2026, 11, day, h, m, tzinfo=TZ)


def test_period_id_follows_hours(cfg):
    a = N.period_id(cfg, T(21))
    b = N.period_id(cfg, T(18, 59, day=20))
    c = N.period_id(cfg, T(19, 0, day=20))
    assert a == b and a != c and a.startswith("p00000-")
    cfg["period"]["hours"] = 1
    assert N.period_id(cfg, T(21, 30)) == "p00002-202611192100"


def test_window_bounds_and_midnight():
    s, e = G.window_bounds("20:00-23:50", T(21))
    assert (s, e) == (T(20), T(23, 50))
    assert G.in_train_window("20:00-23:50", T(20)) and not G.in_train_window("20:00-23:50", T(23, 50))
    s, e = G.window_bounds("22:00-02:00", T(1, day=20))
    assert s == T(22, day=19) and e == T(2, day=20)
    assert G.in_train_window("22:00-02:00", T(23)) and not G.in_train_window("22:00-02:00", T(12))


def stages_log():
    calls = []

    def mk(name, fail_once=False, gpu=False, res=None):
        state = {"failed": False}

        def fn(ctx):
            calls.append(name)
            if fail_once and not state["failed"]:
                state["failed"] = True
                raise RuntimeError(f"{name} boom")
            return res or {"ok": True}
        return N.Stage(name, fn, gpu)
    return calls, mk


def test_run_resume_skips_done_stages(cfg):
    calls, mk = stages_log()
    stages = [mk("a"), mk("b", fail_once=True, gpu=True), mk("c")]
    clear = lambda ctx: (True, "clear")
    with pytest.raises(RuntimeError):
        N.run(cfg, stages, now=T(20, 5), guard_wait=clear, now_fn=lambda: T(20, 5), log=lambda s: None)
    st = N.run(cfg, stages, now=T(20, 6), guard_wait=clear, now_fn=lambda: T(20, 6), log=lambda s: None)
    assert calls == ["a", "b", "b", "c"] and st["finished"] and st["attempts"] == 2
    assert st["errors"][0]["stage"] == "b"
    run_dir = Path(cfg["paths"]["state_dir"]) / "runs" / st["period"]
    assert "OPEN REMINDERS: 0" in (run_dir / "nightly.log").read_text() and not (run_dir / "lock").exists()


def test_gpu_stage_stops_at_deadline_and_on_guard(cfg):
    calls, mk = stages_log()
    stages = [mk("cpu"), mk("gpu", gpu=True)]
    cfg["period"]["train_window"] = "20:00-23:50"
    st = N.run(cfg, stages, now=T(23, 55), guard_wait=lambda c: (True, ""), now_fn=lambda: T(23, 55), log=lambda s: None, period="pX")
    assert calls == ["cpu"] and "deadline" in st["stopped"]
    calls2, mk2 = stages_log()
    st2 = N.run(cfg, [mk2("gpu", gpu=True)], now=T(20, 30), guard_wait=lambda c: (False, "reserved by oldproj"),
                now_fn=lambda: T(20, 30), log=lambda s: None, period="pY")
    assert calls2 == [] and "oldproj" in st2["stopped"]


def test_lock_blocks_second_live_run(cfg):
    run_dir = Path(cfg["paths"]["state_dir"]) / "runs" / "pZ"
    run_dir.mkdir(parents=True)
    (run_dir / "lock").write_text(str(os.getpid()))
    with pytest.raises(N.Locked):
        N.run(cfg, [], now=T(20, 30), period="pZ", log=lambda s: None)
    (run_dir / "lock").write_text("999999")
    st = N.run(cfg, [], now=T(20, 30), period="pZ", log=lambda s: None, guard_wait=lambda c: (True, ""))
    assert st["finished"]


def test_open_reminders_printed_at_top(cfg):
    from coachlab.ledger import Ledger
    L = Ledger(cfg["paths"]["state_dir"])
    L.record("p0", "sft", {"id": "lora-p0-sft-abcdef"}, "reject", {}, ["judge"])
    lines = []
    st = N.run(cfg, [], now=T(20, 1), period="p1", log=lines.append, guard_wait=lambda c: (True, ""))
    assert st["open_reminders"] == ["p0-sft-abcdef"]
    assert any("p0-sft-abcdef" in l and "judge" in l for l in lines[:3])


@pytest.mark.skipif(not GG_PATH.exists(), reason="cluster gpuguard.py not on this machine")
def test_guard_uses_cluster_gpuguard(cfg, tmp_path):
    cfg["guard"]["gpuguard"] = str(GG_PATH)
    gg = G.load_gpuguard(str(GG_PATH))
    rd = Path(cfg["guard"]["reservations_dir"])
    rd.mkdir(parents=True)
    idle = lambda: (700, 0, 0, False)
    assert G.check(cfg, now=T(21), sampler=idle, gg=gg, sleep=lambda s: None) == (True, "no foreign GPU load")
    assert G.check(cfg, now=T(12), sampler=idle, gg=gg, sleep=lambda s: None)[1] == "outside train window"
    render = lambda: (700 + 20000, 99, 0, False)
    ok, why = G.check(cfg, now=T(21), sampler=render, gg=gg, sleep=lambda s: None)
    assert not ok and "foreign" in why
    (rd / "oldproj.json").write_text(json.dumps({"owner": "oldproj", "windows": "20:00-23:00", "until": "2026-12-01"}))
    assert G.check(cfg, now=T(21), sampler=idle, gg=gg, sleep=lambda s: None) == (False, "reserved by oldproj")
    (rd / "oldproj.json").unlink()
    (rd / "coach.json").write_text(json.dumps({"owner": "prompt-coach", "windows": "20:00-23:50", "until": "2026-12-01"}))
    assert G.check(cfg, now=T(21), sampler=idle, gg=gg, sleep=lambda s: None)[0]


def test_wait_clear_polls_until_deadline(cfg):
    clock = iter([T(20, 0), T(20, 2), T(20, 4)])
    seen = []
    ok, why = G.wait_clear(cfg, T(20, 4), log=seen.append, now_fn=lambda: next(clock), sleep=lambda s: None,
                           sampler=lambda: (0, 0, 0, False), gg=type("GG", (), {"CHECKS": 1, "GAP_S": 0,
                           "active_reservations": staticmethod(lambda now, d: [{"owner": "clip"}]), "judge": staticmethod(lambda s: (False, ""))}))
    assert not ok and "deadline" in why and len(seen) == 2


def test_wait_clear_returns_at_once_outside_window(cfg):
    ok, why = G.wait_clear(cfg, T(23, 50), log=lambda s: None, now_fn=lambda: T(9), sleep=lambda s: (_ for _ in ()).throw(AssertionError("slept")))
    assert (ok, why) == (False, "outside train window")


def test_pc_overlay_merges(monkeypatch):
    from coachlab import config as C
    monkeypatch.setenv("COACH_OVERLAY", str(C.LAB / "config.pc.toml"))
    c = C.load()
    assert c["paths"]["data_dir"].startswith("/mnt/c/") and c["gate"]["min_golden"] == 30 and c["scorers"]["nli_model"]


def test_two_overlays_later_wins(monkeypatch):
    from coachlab import config as C
    monkeypatch.setenv("COACH_OVERLAY", f"{C.LAB / 'config.pc.toml'}:{C.LAB / 'config.smoke.toml'}")
    c = C.load()
    assert c["paths"]["state_dir"].endswith("state-smoke") and c["train"]["max_steps"] == 10 and c["guard"]["own_mb"] == 2500
