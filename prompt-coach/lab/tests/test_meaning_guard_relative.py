import json
import os
from types import SimpleNamespace

from coachlab import config as C
from coachlab import gate as G
from coachlab import pc_stages as S


def test_4b_case_now_passes():
    assert G.meaning_guard_pass(10, 21, 128, 0.15)


def test_not_lower_than_champion_fails():
    assert not G.meaning_guard_pass(10, 10, 128, 0.15)
    assert not G.meaning_guard_pass(11, 10, 128, 0.15)


def test_ceiling_is_hard_even_if_champion_is_worse():
    assert not G.meaning_guard_pass(20, 60, 128, 0.15)
    assert G.meaning_guard_pass(19, 60, 128, 0.15)


def test_both_zero_passes():
    assert G.meaning_guard_pass(0, 0, 128, 0.15)


def test_default_config_ceiling_is_15_percent():
    assert C.load()["gate"]["max_guard_fail_rate"] == 0.15


def test_replay_mode_needs_flag_and_log(tmp_path, monkeypatch):
    ctx = SimpleNamespace(run_dir=tmp_path)
    monkeypatch.delenv("COACH_JUDGE_REPLAY", raising=False)
    (tmp_path / "scorer_log.json").write_text(json.dumps({"log": {}, "panel": {}}))
    assert not S.replay_mode(ctx)
    monkeypatch.setenv("COACH_JUDGE_REPLAY", "1")
    assert S.replay_mode(ctx)
    os.remove(tmp_path / "scorer_log.json")
    assert not S.replay_mode(ctx)
