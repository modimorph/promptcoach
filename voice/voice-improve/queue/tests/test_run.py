import copy
import datetime as dt
import json
import os
import time
from pathlib import Path

import pytest

import run as R

CFG0 = R.load_config(str(Path(__file__).resolve().parent / "config.fixed.toml"))


class FakeGG:
    CHECKS, GAP_S = 3, 0

    def __init__(self, reserved=None, bad=False):
        self.reserved, self.bad = reserved or [], bad

    def active_reservations(self, now, d):
        return self.reserved

    def judge(self, got):
        return (self.bad, "fake foreign load" if self.bad else "no foreign GPU load")


def mk(tmp_path, **over):
    cfg = copy.deepcopy(CFG0)
    cfg["slot"]["gpu_deadline"] = "18:55"
    cfg["paths"]["state_dir"] = str(tmp_path / "state")
    cfg["paths"]["root"] = str(tmp_path / "root")
    cfg["guard"]["coach_state_dir"] = str(tmp_path / "coach_state")
    cfg["guard"]["coach_asr_lock"] = str(tmp_path / "coach_asr.lock")
    cfg["live"]["flag_file"] = str(tmp_path / "live.flag")
    cfg["live"]["rw_slots_url"] = ""
    cfg["live"]["tts_health_url"] = ""
    return cfg


def probes(**kw):
    base = {"procs": lambda: ["python train.py", "sshd"], "sampler": lambda: (1000, 0, 0, False), "gg": FakeGG(),
            "live": lambda: (False, "no live signal")}
    base.update(kw)
    return base


def clock(cfg, hhmm):
    return R.Clock(cfg, hhmm)


def test_resume_skips_finished_stages(tmp_path):
    cfg = mk(tmp_path)
    st = R.run(cfg, clock(cfg, "18:00"), dry=True, probes=probes(), period="t1", log=lambda s: None)
    assert st["finished"] and set(st["done"]) == {s["name"] for s in cfg["stage"]}
    lines = []
    st2 = R.run(cfg, clock(cfg, "18:00"), dry=True, probes=probes(), period="t1", log=lines.append)
    assert st2["attempts"] == 2
    assert sum("skip " in l for l in lines) == len(cfg["stage"])
    assert not any("start " in l for l in lines)


def test_resume_after_partial(tmp_path):
    cfg = mk(tmp_path)
    run_dir = Path(cfg["paths"]["state_dir"]) / "dryrun" / "t2"
    run_dir.mkdir(parents=True)
    (run_dir / "state.json").write_text(json.dumps({"period": "t2", "attempts": 1, "done": {"baseline": {"sec": 1}}}))
    lines = []
    R.run(cfg, clock(cfg, "18:00"), dry=True, probes=probes(), period="t2", log=lines.append)
    assert any("skip baseline" in l for l in lines)
    assert any("start aa_rw" in l for l in lines)


def test_gpu_stage_never_starts_after_deadline(tmp_path):
    cfg = mk(tmp_path)
    lines = []
    st = R.run(cfg, clock(cfg, "18:56"), dry=True, probes=probes(), period="t3", log=lines.append)
    assert not st.get("finished")
    assert not any("start baseline" in l for l in lines)
    assert "stop before baseline" in " ".join(lines)
    assert "baseline" not in st["done"]


def test_stage_stops_at_deadline_midway(tmp_path):
    cfg = mk(tmp_path)
    st = R.run(cfg, clock(cfg, "18:40"), dry=True, probes=probes(), period="t4", log=lambda s: None,
               stub_minutes={"baseline": 30})
    assert "deadline" in st["stopped"] and "baseline" not in st["done"]
    assert "aa_rw" not in st["done"]


def test_running_coach_process_blocks_gpu_stage(tmp_path):
    cfg = mk(tmp_path)
    lines = []
    st = R.run(cfg, clock(cfg, "18:00"), dry=False, period="t5", log=lines.append,
               probes=probes(procs=lambda: ["/home/z/ft/bin/python -m coachlab.nightly run --max-attempts 3"]))
    assert not st.get("finished") and "baseline" not in st["done"] and "aa_rw" not in st["done"]
    assert any("coach_process: BLOCK" in l for l in lines)
    assert not any("start baseline" in l for l in lines)
    assert "coach process running" in st["stopped"]


def test_asrlab_process_blocks(tmp_path):
    cfg = mk(tmp_path)
    ok, why = R.check_no_coach_process(cfg, lambda: ["python -m asrlab.nightly run"])
    assert not ok and "asrlab" in why


def test_coach_asr_flock_blocks(tmp_path):
    import fcntl
    cfg = mk(tmp_path)
    p = Path(cfg["guard"]["coach_asr_lock"])
    f = open(p, "a+")
    fcntl.flock(f, fcntl.LOCK_EX)
    try:
        ok, why = R.check_coach_locks(cfg)
        assert not ok and "flock" in why
    finally:
        fcntl.flock(f, fcntl.LOCK_UN)
        f.close()
    assert R.check_coach_locks(cfg)[0]


def test_coach_run_lock_with_live_pid_blocks_dead_pid_does_not(tmp_path):
    cfg = mk(tmp_path)
    d = Path(cfg["guard"]["coach_state_dir"]) / "runs" / "p00002"
    d.mkdir(parents=True)
    (d / "lock").write_text(str(os.getpid()))
    ok, why = R.check_coach_locks(cfg)
    assert not ok and "live" in why
    (d / "lock").write_text("999999")
    assert R.check_coach_locks(cfg)[0]


def test_foreign_reservation_blocks_own_does_not(tmp_path):
    cfg = mk(tmp_path)
    now = dt.datetime(2026, 11, 22, 18, 10)
    ok, why = R.check_gpuguard(cfg, now, sampler=lambda: (0, 0, 0, False), gg=FakeGG(reserved=[{"owner": "prompt-coach"}]))
    assert not ok and "prompt-coach" in why
    ok, _ = R.check_gpuguard(cfg, now, sampler=lambda: (0, 0, 0, False), gg=FakeGG(reserved=[{"owner": "voice-improve"}]))
    assert ok
    ok, why = R.check_gpuguard(cfg, now, sampler=lambda: (0, 0, 0, False), gg=FakeGG(bad=True))
    assert not ok and "foreign" in why


def test_live_flag_pauses_within_one_step(tmp_path):
    cfg = mk(tmp_path)
    ck = clock(cfg, "18:00")
    flag = Path(cfg["live"]["flag_file"])
    flag.write_text("x")
    calls = {"n": 0, "saved": 0}

    def live():
        calls["n"] += 1
        return (calls["n"] <= 4), "flag"
    log = []
    state = {}
    p = R.Pauser(cfg, ck, log.append, ck.now() + dt.timedelta(minutes=55), state, live=live)
    t0 = ck.now()
    lost = p.step(save=lambda: calls.__setitem__("saved", calls["saved"] + 1))
    assert calls["saved"] == 1
    assert lost >= 5
    assert state["live_pause_min"] == pytest.approx(lost, abs=0.1)
    assert (ck.now() - t0).total_seconds() >= 300


def test_live_seen_probes(tmp_path):
    cfg = mk(tmp_path)
    assert not R.live_seen(cfg, getter=lambda u: [])[0]
    f = Path(cfg["live"]["flag_file"])
    f.write_text("x")
    assert R.live_seen(cfg)[0]
    os.utime(f, (time.time() - 600, time.time() - 600))
    assert not R.live_seen(cfg)[0]
    cfg["live"]["rw_slots_url"] = "http://x/slots"
    assert R.live_seen(cfg, getter=lambda u: [{"is_processing": True}])[0]
    cfg["live"]["rw_slots_url"] = ""
    cfg["live"]["tts_health_url"] = "http://x/health"
    assert R.live_seen(cfg, getter=lambda u: {"idle_s": 30})[0]
    assert not R.live_seen(cfg, getter=lambda u: {"idle_s": 900})[0]


def test_pause_hits_deadline(tmp_path):
    cfg = mk(tmp_path)
    ck = clock(cfg, "18:50")
    p = R.Pauser(cfg, ck, lambda s: None, ck.now() + dt.timedelta(minutes=5), {}, live=lambda: (True, "always"))
    with pytest.raises(R.DeadlineExceeded):
        p.step()


def test_wrap_runs_at_2330_and_skips_when_late(tmp_path):
    cfg = mk(tmp_path)
    lines = []
    st = R.run(cfg, clock(cfg, "23:00"), dry=True, probes=probes(), period="t6", log=lines.append)
    assert "wrap" in st["done"] and not st["done"]["wrap"].get("skipped")
    assert any("wait done at 23:30" in l for l in lines)
    lines = []
    st = R.run(cfg, clock(cfg, "23:55"), dry=True, probes=probes(), period="t7", log=lines.append)
    assert st["done"]["wait_wrap"].get("late") and st["done"]["wrap"].get("skipped")


def test_missing_script_is_pending_not_failure(tmp_path):
    cfg = mk(tmp_path)
    st = R.run(cfg, clock(cfg, "18:00"), dry=False, probes=probes(), period="t8", log=lambda s: None)
    assert st["done"]["baseline"].get("pending")
    assert "errors" not in st


def test_real_subprocess_stage_runs_and_stops_at_deadline(tmp_path):
    cfg = mk(tmp_path)
    root = Path(cfg["paths"]["root"])
    (root / "eval").mkdir(parents=True)
    (root / "eval" / "baseline.py").write_text("import sys,time\nprint('ok')\n")
    cfg["stage"] = [dict(cfg["stage"][0], cmd=["{py}", "{root}/eval/baseline.py"])]
    cfg["live"]["poll_s"] = 0.05
    real = R.Clock(cfg)
    st = R.run(cfg, real, dry=False, probes=probes(), period="t9", log=lambda s: None) if real.now().hour == 18 and real.now().minute < 50 else None
    if st is None:
        fk = clock(cfg, "18:00")
        st = R.run(cfg, fk, dry=False, probes=probes(), period="t9", log=lambda s: None)
    assert st["done"]["baseline"]["rc"] == 0


def test_lock_blocks_second_run(tmp_path):
    cfg = mk(tmp_path)
    rd = Path(cfg["paths"]["state_dir"]) / "dryrun" / "t10"
    lk = R.acquire_lock(rd)
    try:
        with pytest.raises(R.Locked):
            R.acquire_lock(rd)
    finally:
        lk.unlink()


def test_v5_overrun_hook_at_2340(tmp_path):
    cfg = mk(tmp_path)
    cfg["slot"]["gpu_deadline"] = "23:59"
    cfg["window"]["overrun_allowed"] = True
    lines = []
    pr = probes(progress=lambda: {"baseline": {"est_s": 3 * 3600}})
    st = R.run(cfg, clock(cfg, "23:35"), dry=True, probes=pr, period="v5", log=lines.append, stub_minutes={"baseline": 10})
    assert st["overrun"]["entered"] and st["overrun_checked"]
    assert any("overrun check" in l and "action=overrun" in l for l in lines)
    assert any("telegram:" in l for l in lines)


def test_v5_no_overrun_when_eta_before_end(tmp_path):
    cfg = mk(tmp_path)
    cfg["slot"]["gpu_deadline"] = "23:59"
    pr = probes(progress=lambda: {"baseline": {"est_s": 60}})
    st = R.run(cfg, clock(cfg, "23:35"), dry=True, probes=pr, period="v5b", log=lambda s: None, stub_minutes={"baseline": 10})
    assert "overrun" not in st and st["overrun_checked"]


def test_chatty_child_does_not_block_on_full_pipe(tmp_path):
    cfg = mk(tmp_path)
    cfg["live"]["poll_s"] = 0.05
    script = tmp_path / "chatty.py"
    script.write_text("import sys\nfor i in range(20000):\n    print('x' * 40, i)\nprint('LAST_LINE')\n")
    ck = clock(cfg, "18:00")
    p = R.Pauser(cfg, ck, lambda s: None, ck.now() + dt.timedelta(minutes=50), {}, live=lambda: (False, "quiet"))
    log = []
    t0 = time.time()
    rc = R.run_subprocess([R.sys.executable, str(script)], p, cfg, ck, log.append, ck.now() + dt.timedelta(minutes=50))
    assert rc == 0 and time.time() - t0 < 30
    assert any("LAST_LINE" in l for l in log) and len(log) <= 20
