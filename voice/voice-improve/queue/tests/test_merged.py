import copy
import datetime as dt
from pathlib import Path

import run as R
from test_run import FakeGG, mk as mk_legacy

MERGED = R.load_config(str(Path(__file__).resolve().parents[2] / "config.merged.toml"))


def mk(tmp_path):
    cfg = copy.deepcopy(MERGED)
    cfg["stage"] = [st for st in cfg["stage"] if st["name"] != "rw_cycle"]
    cfg["paths"]["state_dir"] = str(tmp_path / "state")
    cfg["paths"]["root"] = str(tmp_path / "root")
    cfg["guard"]["coach_state_dir"] = str(tmp_path / "cs")
    cfg["guard"]["coach_asr_lock"] = str(tmp_path / "lock")
    cfg["live"]["flag_file"] = str(tmp_path / "live.flag")
    cfg["live"]["rw_slots_url"] = ""
    cfg["live"]["tts_health_url"] = ""
    return cfg


def go(cfg, start, mins, probes=None):
    clock = R.Clock(cfg, start)
    p = {"procs": lambda: [], "sampler": lambda: (500, 0, 0, False), "gg": FakeGG(), "live": lambda: (False, "")}
    p.update(probes or {})
    st = R.run(cfg, clock, dry=True, period="t1", log=lambda s: None, probes=p, stub_minutes=mins)
    return st, clock


def slots(st):
    return {s["stage"]: s for s in st["slots"]}


def test_default_config_stays_fixed_mode():
    assert not R.soft_mode(R.load_config(str(Path(__file__).resolve().parent / "config.fixed.toml")))
    assert R.soft_mode(MERGED)


def test_early_finish_hands_time_to_next_slot(tmp_path):
    st, _ = go(mk(tmp_path), "19:00", {"voice_extras": 0, "coach_rewriter": 70, "coach_asr": 30})
    s = slots(st)
    assert s["coach_rewriter"]["end"][11:16] == "20:10"
    assert s["coach_asr"]["start"][11:16] == "20:10"
    assert st["finished"]


def test_budget_spent_ends_slot_and_continues(tmp_path):
    cfg = mk(tmp_path)
    for x in cfg["stage"]:
        if x["name"] == "voice_extras":
            x["budget_min"] = 20
    st, _ = go(cfg, "18:00", {"voice_extras": 90, "coach_rewriter": 10, "coach_asr": 10})
    s = slots(st)
    assert s["voice_extras"]["why"] == "budget" and s["voice_extras"]["end"][11:16] == "18:20"
    assert s["coach_rewriter"]["start"][11:16] == "18:20"
    assert st["finished"]


def test_live_use_pauses_and_extends_budget(tmp_path):
    cfg = mk(tmp_path)
    cfg["stage"][0]["budget_min"] = 30
    calls = {"n": 0}

    def live():
        calls["n"] += 1
        return (calls["n"] <= 3, "fake live")
    st, _ = go(cfg, "18:00", {"voice_extras": 25, "coach_rewriter": 5, "coach_asr": 5}, {"live": live})
    s = slots(st)
    assert st["live_pause_min"] > 0
    assert s["voice_extras"]["why"] == "done"


def test_failed_coach_job_does_not_stop_the_rest(tmp_path, monkeypatch):
    cfg = mk(tmp_path)
    cfg["stage"] = cfg["stage"][:3]
    cfg["stage"][0]["cmd"] = ["/bin/sh", "-c", "exit 0"]
    cfg["stage"][1]["cmd"] = ["/bin/sh", "-c", "exit 7"]
    cfg["stage"][1].pop("env"); cfg["stage"][1]["cwd"] = str(tmp_path)
    cfg["stage"][2]["cmd"] = ["/bin/sh", "-c", "exit 0"]
    cfg["stage"][2].pop("env"); cfg["stage"][2]["cwd"] = str(tmp_path)
    p = {"procs": lambda: [], "sampler": lambda: (500, 0, 0, False), "gg": FakeGG(), "live": lambda: (False, "")}
    cfg["live"]["poll_s"] = 0
    st = R.run(cfg, R.Clock(cfg, "19:00"), dry=False, period="t2", log=lambda s: None, probes=p)
    assert st["done"]["coach_rewriter"].get("failed")
    assert "coach_asr" in st["done"] and not st["done"]["coach_asr"].get("failed")
    assert "voice_extras" in st["done"]


def _real_cfg(tmp_path, rcs: dict, keep_rw=True):
    cfg = copy.deepcopy(MERGED)
    cfg["paths"].update(state_dir=str(tmp_path / "state"), root=str(tmp_path / "root"))
    cfg["guard"].update(coach_state_dir=str(tmp_path / "cs"), coach_asr_lock=str(tmp_path / "lock"))
    cfg["live"].update(flag_file=str(tmp_path / "live.flag"), rw_slots_url="", tts_health_url="", poll_s=0)
    if not keep_rw:
        cfg["stage"] = [s for s in cfg["stage"] if s["name"] != "rw_cycle"]
    for s in cfg["stage"]:
        if s["kind"] in ("gpu", "coach", "wrap"):
            s["cmd"] = ["/bin/sh", "-c", f"exit {rcs.get(s['name'], 0)}"]
            s.pop("env", None)
            s["cwd"] = str(tmp_path)
    return cfg


P_OK = {"procs": lambda: [], "sampler": lambda: (500, 0, 0, False), "live": lambda: (False, "")}


def test_stage_order_rw_cycle_first_in_voice_slot():
    names = [s["name"] for s in MERGED["stage"]]
    assert names[:2] == ["rw_cycle", "voice_extras"]
    assert names.index("voice_extras") < names.index("coach_rewriter") < names.index("coach_asr") < names.index("coach_asr_gate") < names.index("wrap")
    starts = {s["name"]: s.get("start_by") for s in MERGED["stage"]}
    assert (starts["coach_rewriter"], starts["coach_asr"]) == (None, None)
    rw = MERGED["stage"][names.index("rw_cycle")]
    assert rw["cmd"][-2:] == ["--deadline", "{slot_end}"]


def test_voice_overrun_never_delays_coach_slot(tmp_path):
    cfg = copy.deepcopy(MERGED)
    cfg["paths"]["state_dir"] = str(tmp_path / "state")
    cfg["live"]["rw_slots_url"] = ""
    st, _ = go(cfg, "18:00", {"rw_cycle": 200, "voice_extras": 30, "coach_rewriter": 60, "coach_asr": 70, "coach_asr_gate": 5},
               {"gg": FakeGG()})
    s = slots(st)
    assert s["rw_cycle"]["end"][11:16] == "20:30" and s["rw_cycle"]["why"] == "budget"
    assert s["voice_extras"]["start"][11:16] == "20:30" and s["voice_extras"]["why"] == "done"
    assert s["coach_rewriter"]["start"][11:16] == "21:00" and s["coach_rewriter"]["why"] == "done"
    assert s["coach_asr"]["start"][11:16] == "22:00" and s["coach_asr"]["why"] == "done"
    assert s["coach_asr_gate"]["start"][11:16] == "23:10" and s["coach_asr_gate"]["why"] == "done"
    assert st["finished"] and st["done"]["wrap"] == {"stub": True}


def test_guard_block_past_start_by_skips_voice_not_coach(tmp_path):
    cfg = _real_cfg(tmp_path, {})
    clock = R.Clock(cfg, "18:00")
    gg = FakeGG()
    stop = clock.now().replace(hour=19, minute=5)
    gg.judge = lambda got: ((clock.now() < stop), "fake foreign load")
    st = R.run(cfg, clock, dry=False, period="t3", log=lambda s: None, probes={**P_OK, "gg": gg})
    s = slots(st)
    assert s["rw_cycle"]["start"][11:16] == "19:05" and s["rw_cycle"]["why"] == "done"
    assert "stopped" not in st
    assert s["coach_rewriter"]["why"] == "done"
    assert s["coach_asr"]["why"] == "done" and s["coach_asr_gate"]["why"] == "done"
    assert st["finished"] and st["done"]["wrap"] == {"rc": 0}


def test_late_start_still_runs_rw_cycle_first(tmp_path):
    cfg = copy.deepcopy(MERGED)
    cfg["paths"]["state_dir"] = str(tmp_path / "state")
    cfg["live"]["rw_slots_url"] = ""
    st, _ = go(cfg, "21:40", {"rw_cycle": 20, "voice_extras": 10, "coach_rewriter": 20, "coach_asr": 20, "coach_asr_gate": 5}, {"gg": FakeGG()})
    s = slots(st)
    assert s["rw_cycle"]["start"][11:16] == "21:40" and s["rw_cycle"]["why"] == "done"
    assert s["coach_rewriter"]["why"] == "done" and s["coach_asr"]["start"][11:16] == "22:30"


def test_failed_voice_job_never_skips_coach_and_wrap_runs(tmp_path):
    cfg = _real_cfg(tmp_path, {"rw_cycle": 3, "voice_extras": 9})
    st = R.run(cfg, R.Clock(cfg, "18:00"), dry=False, period="t4", log=lambda s: None, probes={**P_OK, "gg": FakeGG()})
    assert st["done"]["rw_cycle"]["failed"] and st["done"]["voice_extras"]["failed"]
    for n in ("coach_rewriter", "coach_asr", "coach_asr_gate"):
        assert st["done"][n] == {"sec": st["done"][n]["sec"], "rc": 0}
    assert st["done"]["wrap"] == {"rc": 0} and st["finished"]


def test_failed_coach_jobs_never_stop_the_wrap(tmp_path):
    cfg = _real_cfg(tmp_path, {"coach_rewriter": 1, "coach_asr": 2, "coach_asr_gate": 3})
    st = R.run(cfg, R.Clock(cfg, "18:00"), dry=False, period="t5", log=lambda s: None, probes={**P_OK, "gg": FakeGG()})
    assert all(st["done"][n]["failed"] for n in ("coach_rewriter", "coach_asr", "coach_asr_gate"))
    assert st["done"]["wrap"] == {"rc": 0} and st["finished"]
    assert [e["stage"] for e in st["errors"]] == ["coach_rewriter", "coach_asr", "coach_asr_gate"]


def test_fixed_mode_ignores_start_by(tmp_path):
    cfg = mk(tmp_path)
    cfg["mode"]["merged"] = False
    now = dt.datetime(2026, 11, 23, 18, 0)
    assert R.stage_deadline(cfg, cfg["stage"][0], now, now.replace(hour=18, minute=55), now.replace(hour=19)) == now.replace(hour=18, minute=55)


def test_coach_reservation_is_own_in_merged_mode(tmp_path):
    cfg = mk(tmp_path)
    gg = FakeGG(reserved=[{"owner": "prompt-coach"}])
    ok, why = R.check_gpuguard(cfg, dt.datetime(2026, 11, 23, 19, 30), sampler=lambda: (500, 0, 0, False), gg=gg, sleep=lambda s: None)
    assert ok
    gg2 = FakeGG(reserved=[{"owner": "someone-else"}])
    assert not R.check_gpuguard(cfg, dt.datetime(2026, 11, 23, 19, 30), sampler=lambda: (500, 0, 0, False), gg=gg2, sleep=lambda s: None)[0]
