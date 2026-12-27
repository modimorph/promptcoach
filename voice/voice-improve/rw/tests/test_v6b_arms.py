import datetime as dt
import json

import pytest

from rw import grpo as G, selfdistill as SD

OK = lambda s, o: {"guard_fail": False, "viol": []}


def adapter(tmp_path, r):
    d = tmp_path / f"ad{r}"
    d.mkdir(exist_ok=True)
    (d / "adapter_config.json").write_text(json.dumps({"r": r}))
    return d


def rows(n, fix=True):
    return [{"src": f"so um item number {i} is here", "fix": f"item number {i} is here" if fix else None} for i in range(n)]


class FakeEngine:
    def __init__(self, stopped=False):
        self.calls = 0
        self.stopped = stopped

    def __call__(self, rows_, out_dir, hp, sft, steps, rank, aud, dl, tc):
        self.calls += 1
        for s in range(1, steps + 1):
            aud.at_step(s, lambda its: [i["fix"] for i in its])
        ad = out_dir / "adapter"
        ad.mkdir(parents=True, exist_ok=True)
        return {"steps_done": steps, "adapter": str(ad), "reward_mean": 1.0, "step_s_mean": 0.1, "stopped_by_audit": self.stopped,
                "ab": [{"id": "a0", "src": "x", "out": "y"}]}


CFG3 = {"lora_rank": 16, "group_size": 4, "kl_beta": 0.04, "learning_rate": 1e-5, "max_steps": 10}


def test_rank4_rl_run_refused(tmp_path):
    eng = FakeEngine()
    with pytest.raises(ValueError, match="rank 4"):
        G.run(rows(6), tmp_path / "o", adapter(tmp_path, 4), CFG3, smoke=True, engine=eng, scorer=OK)
    assert eng.calls == 0
    with pytest.raises(ValueError, match="rank 4"):
        G.run(rows(6), tmp_path / "o", adapter(tmp_path, 16), {**CFG3, "lora_rank": 4}, smoke=True, engine=eng, scorer=OK)
    with pytest.raises(ValueError, match="rank 4"):
        SD.run(rows(60), tmp_path / "o", adapter(tmp_path, 4), {"lora_rank": 16}, smoke=True, engine=eng, scorer=OK, tc={"max_steps": 5})
    assert eng.calls == 0


def test_grpo_hypers_must_come_from_arms_toml(tmp_path):
    eng = FakeEngine()
    cfg = {k: v for k, v in CFG3.items() if k != "learning_rate"}
    with pytest.raises(ValueError, match="learning_rate"):
        G.run(rows(6), tmp_path / "o", adapter(tmp_path, 8), cfg, smoke=True, engine=eng, scorer=OK)
    assert eng.calls == 0


def test_real_arms_toml_has_no_grpo_hypers_so_refused():
    cfg = G.arm_cfg("R3")
    assert cfg["lora_rank"] >= 8
    if any(cfg.get(k) is None for k in G.HYPER_KEYS):
        with pytest.raises(ValueError):
            G.hypers(cfg)


def test_grpo_smoke_writes_candidate(tmp_path):
    eng = FakeEngine()
    rec = G.run(rows(6), tmp_path / "o", adapter(tmp_path, 16), CFG3, smoke=True, engine=eng, scorer=OK)
    assert rec["status"] == "ok" and rec["steps_done"] == 10 and rec["promotable"] is False
    assert rec["gguf"] == "pending" and rec["load_test"] == "pending"
    c = json.loads((tmp_path / "o" / "candidate.json").read_text())
    assert c["arm"] == "R3" and c["ab_n"] == 1 and c["audit_hack_rates"]


def test_grpo_audit_rise_aborts(tmp_path):
    class Hacky(FakeEngine):
        def __call__(self, rows_, out_dir, hp, sft, steps, rank, aud, dl, tc):
            aud.at_step(1, lambda its: [i["fix"] for i in its])
            aud.at_step(2, lambda its: [i["fix"].replace("item", "items") for i in its])
            return {"steps_done": 2, "adapter": None, "stopped_by_audit": aud.stopped}
    rec = G.run(rows(6), tmp_path / "o", adapter(tmp_path, 16), CFG3, smoke=True, engine=Hacky(), scorer=OK)
    assert rec["status"].startswith("ABORTED")


def test_r4_skipped_data_under_50(tmp_path):
    eng = FakeEngine()
    cfg = {"lora_rank": 16, "recipe": {"min_fix_edits": 50}}
    rec = SD.run(rows(49) + rows(30, fix=False), tmp_path / "o", adapter(tmp_path, 16), cfg, engine=eng)
    assert rec["status"] == "SKIPPED: data" and rec["results_entry"] == "SKIPPED: data" and rec["fix_rows"] == 49
    assert eng.calls == 0
    assert json.loads((tmp_path / "o" / "candidate.json").read_text())["status"] == "SKIPPED: data"


def test_r4_smoke_with_50(tmp_path):
    eng = FakeEngine()
    cfg = {"lora_rank": 16, "recipe": {"min_fix_edits": 50}}
    rec = SD.run(rows(50), tmp_path / "o", adapter(tmp_path, 8), cfg, smoke=True, engine=eng, scorer=OK)
    assert rec["status"] == "ok" and rec["rank"] == 8 and rec["fix_rows"] == 50 and eng.calls == 1


def test_teacher_sees_fix_student_does_not():
    it = {"src": "so um ship it", "fix": "ship it", "prev": ""}
    assert "Their fix: ship it" in SD.teacher_user(it)
    assert "Their fix" not in SD.student_user(it)


def test_distill_loss_zero_when_equal_positive_when_not():
    torch = pytest.importorskip("torch")
    a = torch.randn(1, 3, 7)
    m = torch.ones(1, 3)
    assert float(SD.distill_loss(a, a.clone(), m)) == pytest.approx(0.0, abs=1e-6)
    assert float(SD.distill_loss(a, torch.randn(1, 3, 7), m)) > 0


def test_schedule_and_window(tmp_path):
    assert G.scheduled("R3", "2026-11-29") and not G.scheduled("R3", "2026-11-28")
    assert G.scheduled("R4", "2026-11-28") and G.scheduled("R4", "2026-11-29")
    t = lambda h, m: dt.datetime(2026, 11, 29, h, m)
    assert G.gate_run("R3", True, t(20, 0)).startswith("refused")
    assert G.gate_run("R3", True, t(14, 0)) is None
    assert G.gate_run("R3", False, dt.datetime(2026, 11, 28, 19, 30)).startswith("SKIPPED")
    assert G.gate_run("R3", False, t(19, 30)) is None
