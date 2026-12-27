import datetime as dt
import json
import types

import pytest

from coachlab import pc_stages as PS
from coachlab import week as W
from coachlab.ledger import Ledger

REAL = W.load(W.LAB / "week_schedule.toml")


def test_real_schedule_is_complete_and_valid():
    assert REAL is not None
    nights = [n["date"] for n in REAL["night"]]
    assert nights == [f"2026-11-{d}" for d in range(20, 27)], "one arm per night, 20-26 Nov"
    for n in REAL["night"]:
        assert n["arm"] in ("sft", "kto", "dpo") and all(a in ("sft", "kto", "dpo") for a in n.get("fallback", []))
        assert set(n.get("train", {})) <= W.TRAIN_KEYS and set(n.get("fallback_train", {})) <= W.TRAIN_KEYS
        assert n["hypothesis"]
    m = REAL["min"]
    assert m["kto"] >= 40 and m["dpo"] >= 30 and m["sft"] >= 50 and m["rl_heldout"] >= 30
    import tomllib
    cfg = tomllib.load(open(W.LAB / "config.toml", "rb"))
    for a in ("sft", "kto", "dpo"):
        assert m[a] >= cfg["train"]["min_rows"][a]
    r = REAL["day_rules"]
    assert r["port"] == 8083 and "8085" not in r["url"]
    for d in REAL["day"]:
        assert dt.date.fromisoformat(d["date"]).isoformat() == d["date"] and d["arms"] and d["hypothesis"]


def test_day_lab_never_overlaps_training_window():
    s, e = REAL["day_rules"]["never"].split("-")
    assert s <= "19:30" and e >= "08:00", "the day lab must stay out of 19:30-08:00 (training 20:00-23:45, PC off 00:00-08:00)"
    assert REAL["day_rules"]["stop_by"] <= s


def test_period_date():
    assert W.period_date("p00001-202611202000") == dt.date(2026, 11, 20)
    assert W.period_date("p00000-202611192000-q06") == dt.date(2026, 11, 19)
    assert W.period_date("p00003-x") is None


def test_night_lookup_outside_week_is_none():
    assert W.night(REAL, dt.date(2026, 11, 19)) is None
    assert W.night(REAL, dt.date(2026, 11, 28)) is None
    assert W.night(REAL, dt.date(2026, 11, 24))["arm"] == "kto"


MINS = {"sft": 50, "kto": 40, "kto_each_class": 10, "dpo": 30, "dpo_post_edit": 15, "rl_heldout": 30}


def test_pick_falls_back_when_kto_is_short():
    n = {"id": "N2", "arm": "kto", "fallback": ["sft"], "init": "champion_or_sft", "fallback_train": {"lr": 5e-5}, "hypothesis": "h"}
    wk = W.pick(n, {"sft": 185, "kto": 12, "heldout": 40}, {"kto_true": 8, "kto_false": 4}, MINS)
    assert wk["arm"] == "sft" and wk["fallback_used"] and wk["train"] == {"lr": 5e-5} and wk["init"] == "base"
    assert "kto rows 12 < 40" in wk["skipped"][0]


def test_pick_kto_needs_both_classes_and_heldout():
    n = {"arm": "kto", "fallback": []}
    assert W.pick(n, {"kto": 60, "heldout": 40}, {"kto_true": 55, "kto_false": 5}, MINS)["arm"] is None
    assert W.pick(n, {"kto": 60, "heldout": 10}, {"kto_true": 30, "kto_false": 30}, MINS)["arm"] is None
    ok = W.pick(n, {"kto": 60, "heldout": 30}, {"kto_true": 30, "kto_false": 30}, MINS)
    assert ok["arm"] == "kto" and not ok["fallback_used"]


def test_pick_dpo_needs_post_edit_pairs():
    n = {"arm": "dpo", "fallback": []}
    assert W.pick(n, {"dpo": 40, "heldout": 30}, {"dpo_post_edit": 10}, MINS)["arm"] is None
    assert W.pick(n, {"dpo": 40, "heldout": 30}, {"dpo_post_edit": 15}, MINS)["arm"] == "dpo"


def test_bad_override_key_is_refused():
    with pytest.raises(ValueError):
        W.pick({"arm": "sft", "train": {"batch_size": 64}}, {"sft": 99}, {}, MINS)


def test_apply_train_lr_beats_lr_by_arm():
    t = W.apply_train({"lr": 1e-4, "lr_by_arm": {"kto": 1e-5}, "lora_r": 16}, "kto", {"lr": 3e-6, "lora_r": 32})
    from coachlab import train as TR
    assert TR.arm_lr(t, "kto") == 3e-6 and t["lora_r"] == 32


def _row_kto(label):
    return {"prompt": [{"role": "user", "content": "x"}], "completion": [{"role": "assistant", "content": "y"}], "label": label}


def test_class_counts(tmp_path):
    (tmp_path / "kto.jsonl").write_text("\n".join(json.dumps(_row_kto(b)) for b in (True, True, False)))
    dp = [{"prompt": [{"role": "system", "content": "s"}, {"role": "user", "content": "orig"}],
           "chosen": [{"role": "assistant", "content": c}], "rejected": [{"role": "assistant", "content": "r"}]} for c in ("orig", "edited")]
    (tmp_path / "dpo.jsonl").write_text("\n".join(json.dumps(r) for r in dp))
    assert W.class_counts(tmp_path) == {"kto_true": 2, "kto_false": 1, "dpo_post_edit": 1}


def _ctx(tmp_path, period, counts, sched_text, monkeypatch, champion=None):
    p = tmp_path / "week.toml"
    p.write_text(sched_text)
    monkeypatch.setenv("COACH_WEEK_SCHEDULE", str(p))
    (tmp_path / "data" / "golden").mkdir(parents=True)
    (tmp_path / "data" / "golden" / "golden.lock").write_text("{}")
    (tmp_path / "data" / "datasets" / period).mkdir(parents=True)
    L = Ledger(tmp_path / "state")
    if champion:
        L.set_champion(champion)
    logs = []
    return types.SimpleNamespace(cfg={"train": {"base_model": "b", "arm_rotation": ["sft", "kto", "dpo"],
                                                "min_rows": {"sft": 50, "kto": 40, "dpo": 30}, "lr": 1e-4},
                                      "paths": {"data_dir": str(tmp_path / "data"), "state_dir": str(tmp_path / "state")}},
                                 period=period, ledger=L, state={"done": {"datasets": counts}}, log=logs.append), logs


SCHED = """
[week]
start = "2026-11-20"
end = "2026-11-27"
[min]
sft = 50
kto = 40
kto_each_class = 10
dpo = 30
dpo_post_edit = 15
rl_heldout = 30
[[night]]
date = "2026-11-21"
id = "N2"
arm = "kto"
fallback = ["sft"]
init = "champion_or_sft"
hypothesis = "h"
fallback_train = { max_steps = 150 }
"""


def test_choose_arm_uses_schedule_and_logs_fallback(tmp_path, monkeypatch):
    ctx, logs = _ctx(tmp_path, "p00002-202611212000", {"sft": 185, "kto": 3, "heldout": 0}, SCHED, monkeypatch)
    out = PS.choose_arm(ctx)
    assert out["arm"] == "sft" and out["week"]["fallback_used"] and out["week"]["train"] == {"max_steps": 150}
    assert out["init_adapter"] is None and any("N2" in x for x in logs)


def test_choose_arm_schedule_skip_is_logged_in_ledger(tmp_path, monkeypatch):
    ctx, _ = _ctx(tmp_path, "p00002-202611212000", {"sft": 10, "kto": 3}, SCHED, monkeypatch)
    out = PS.choose_arm(ctx)
    assert out["stop_period"] and "week schedule" in out["why"]
    assert ctx.ledger.entries()[-1]["decision"] == "skipped"


def test_choose_arm_kto_inits_from_latest_sft_when_champion_is_base(tmp_path, monkeypatch):
    ctx, _ = _ctx(tmp_path, "p00002-202611212000", {"sft": 185, "kto": 60, "heldout": 30}, SCHED, monkeypatch)
    ds = tmp_path / "data" / "datasets" / "p00002-202611212000"
    (ds / "kto.jsonl").write_text("\n".join(json.dumps(_row_kto(i % 2 == 0)) for i in range(60)))
    monkeypatch.setenv("COACH_ADAPTER_DIR", str(tmp_path / "adapters"))
    (tmp_path / "adapters" / "p00001-202611202000" / "sft" / "adapter").mkdir(parents=True)
    ctx.ledger.record("p00001-202611202000", "sft", {"id": "lora-p00001-sft-abcdef"}, "reject", {}, ["quality"])
    out = PS.choose_arm(ctx)
    assert out["arm"] == "kto" and out["init_adapter"].endswith("p00001-202611202000/sft/adapter")


def test_period_outside_schedule_keeps_old_rotation(tmp_path, monkeypatch):
    ctx, _ = _ctx(tmp_path, "p00009-202612012000", {"sft": 185}, SCHED, monkeypatch)
    out = PS.choose_arm(ctx)
    assert out["arm"] == "sft" and "week" not in out


def test_train_stage_applies_overrides(tmp_path, monkeypatch):
    seen = {}
    import coachlab.train as TR

    def fake_train(arm, data, out, cfg, deadline, **kw):
        seen.update(cfg["train"])
        return {"id": "x", "adapter": str(out), "rows": 1, "steps_done": 1, "train_loss": 0.1, "stopped_by_deadline": False}
    monkeypatch.setattr(TR, "train", fake_train)
    monkeypatch.setenv("COACH_ADAPTER_DIR", str(tmp_path / "adapters"))
    ctx = types.SimpleNamespace(cfg={"train": {"lr": 1e-4, "max_steps": 300}, "paths": {"data_dir": str(tmp_path), "state_dir": str(tmp_path)}},
                                period="p00002-202611212000", train_deadline=dt.datetime(2026, 11, 22, 5, 0),
                                state={"done": {"choose_arm": {"arm": "sft", "addresses": [], "week": {"train": {"max_steps": 150}}}}})
    PS.train(ctx)
    assert seen["max_steps"] == 150 and ctx.cfg["train"]["max_steps"] == 300
