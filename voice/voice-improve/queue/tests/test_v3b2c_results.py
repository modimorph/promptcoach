import importlib.util
import json
import sys
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib

import pytest

QUEUE = Path(__file__).resolve().parents[1]
ROOT = QUEUE.parent
sys.path.insert(0, str(ROOT))
import results as R  # noqa: E402

_spec = importlib.util.spec_from_file_location("render_results_log", ROOT / "ops" / "render_results_log.py")
RL = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(RL)

NIGHT = "20261125"


def _dec(state, model, rec, seed2=False):
    p = state / "decisions" / f"{NIGHT}-{model}{'-seed2' if seed2 else ''}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rec))


def _prim(gain, mde=0.02):
    return {"metric": "wer_rel", "gain": gain, "mde": mde, "lo": -0.2, "hi": -0.05, "ok": True}


def _stub_night(state):
    _dec(state, "rw", {"verdict": "would_not", "failing": ["veto:guard"], "data": {"coach": 120, "voice": 30, "synthetic": 0},
                       "dataset_sha256": "a" * 64, "vetoes": [{"name": "guard", "pass": False}], "primary": "pending: no A/B labels"})
    asr = {"verdict": "would_promote", "failing": [], "dataset_sha256": "b" * 64, "primary": _prim(0.06), "arm": "A1", "seed": 1,
           "vetoes": [{"name": "noreg", "pass": True}], "data": {"real_min": 18}}
    _dec(state, "asr", asr)
    _dec(state, "asr", {**asr, "seed": 2, "primary": _prim(0.05)}, seed2=True)
    _dec(state, "tts", {"verdict": "no_candidate", "failing": ["train:SKIPPED: deadline"], "data": {}})


def test_arms_toml_covers_every_arm_with_budget():
    arms = R.load_arms()["arm"]
    want = {"R0", "R1", "R2", "R3", "R4", "R5", "A0", "A1", "A2", "A3", "S0", "S25", "S50", "S75", "P0", "P10", "P25", "T0", "T1"}
    assert want <= set(arms)
    for k, a in arms.items():
        assert a["budget_min"] > 0 and a["model"] in R.MODELS and "recipe" in a, k
    for k in ("R3", "R4"):
        assert arms[k]["lora_rank"] >= 8


def test_arms_shares_match_protocol_v2():
    arms = R.load_arms()["arm"]
    v2 = tomllib.loads((ROOT / "eval" / "protocol_v2.toml").read_text())
    assert sorted(arms[k]["recipe"]["synthetic_pct"] for k in ("S0", "S25", "S50", "S75")) == v2["synthetic"]["asr"]["arm_shares_pct"]
    assert sorted(arms[k]["recipe"]["replay_pct"] for k in ("P0", "P10", "P25")) == v2["replay"]["arm_shares_pct"]
    assert arms["R5"]["scales"] == v2["control_vector"]["scales"]


def test_schedule_arms_exist_in_arms_toml():
    arms = R.load_arms()["arm"]
    sch = tomllib.loads((QUEUE / "arms_schedule.toml").read_text())
    assert [n["id"] for n in sch["night"]] == [f"N{i}" for i in range(1, 9)]
    for n in sch["night"]:
        for j in n["job"]:
            for a in j["arms"]:
                assert a in arms, (n["id"], a)
    assert sch["priority"]["drop_order"] == ["optional", "scheduled", "confirm"]


def test_dry_run_night_three_entries(tmp_path):
    state = tmp_path / "state"
    _stub_night(state)
    es = R.entries_for_night(state, NIGHT, issues=["verify_eval end ok (10 files, digest abc)"], promoted={"asr": True})
    assert len(es) == 3
    by = {e["model"]: e for e in es}
    assert by["asr"]["verdict"] == "PROMOTE" and by["rewriter"]["verdict"] == "KEEP" and by["tts"]["verdict"].startswith("SKIPPED: ")
    assert by["tts"]["verdict"] == "SKIPPED: time"
    assert by["asr"]["metrics"]["delta"] == 0.06 and by["asr"]["metrics"]["seed2_delta"] == 0.05
    assert by["asr"]["metrics"]["ci95"] == [-0.2, -0.05]
    assert all(e["issues"].startswith("verify_eval end ok") for e in es)
    res = tmp_path / "results.jsonl"
    assert [R.append_entry(e, res) for e in es] == [True] * 3
    assert [R.append_entry(e, res) for e in es] == [False] * 3
    assert len(R.read_all(res)) == 3
    out = tmp_path / "results-log.md"
    out.write_text("# Results log\n\nhand-written head\n\n" + RL.MARKER + "\n\nold table\n")
    assert RL.render(res, out) == 3
    txt = out.read_text()
    assert txt.startswith("# Results log\n\nhand-written head") and "old table" not in txt
    body = txt.split(RL.MARKER, 1)[1]
    assert "| date | model | arm | data mix | metrics vs champion | verdict | issues | next idea |" in body
    assert body.count("| PROMOTE |") == 1 and body.count("| KEEP |") == 1 and body.count("| SKIPPED: time |") == 1
    assert "Entries: 3 (KEEP 1, PROMOTE 1, SKIPPED 1)" in body
    print(body)


def test_seed2_failure_gives_keep(tmp_path):
    state = tmp_path / "state"
    asr = {"verdict": "would_promote", "failing": [], "dataset_sha256": "b" * 64, "primary": _prim(0.06)}
    _dec(state, "asr", asr)
    _dec(state, "asr", {"verdict": "would_not", "failing": ["primary:wer_rel"], "dataset_sha256": "b" * 64}, seed2=True)
    (e,) = R.entries_for_night(state, NIGHT)
    assert e["verdict"] == "KEEP" and "seed 2 failed" in e["issues"]


def test_validation_refuses_bad_and_long_entries(tmp_path):
    e = R.skipped_entry(night=NIGHT, model="rw", arm="R4-s1", reason="data")
    R.validate(e)
    with pytest.raises(R.BadEntry):
        R.validate({k: v for k, v in e.items() if k != "next_idea"})
    with pytest.raises(R.BadEntry):
        R.validate({**e, "verdict": "WIN"})
    with pytest.raises(R.BadEntry):
        R.validate({**e, "issues": "x" * (R.MAX_STR + 1)})
    with pytest.raises(R.BadEntry):
        R.validate({**e, "transcript": "hi"})
    assert R.append_entry({**e, "verdict": "SKIPPED: Y9"}, tmp_path / "r.jsonl")


def test_budget_stamp_and_clock():
    ok = R.budget_stamp("R1", minutes_used=29.0)
    assert ok["budget_min"] == 30 and ok["over_budget"] is False and ok["issue"] == ""
    over = R.budget_stamp("R1", minutes_used=41.234, stopped_at_checkpoint=True)
    assert over["over_budget"] is True and over["issue"] == "over budget (41.2 of 30 min; stopped at checkpoint)"
    t = [0.0]
    c = R.BudgetClock("R1", now=lambda: t[0])
    t[0] = 29 * 60
    assert c.checkpoint() is False
    t[0] = 31 * 60
    assert c.checkpoint() is True and c.stamp()["over_budget"] is True


def test_over_budget_reaches_issues_cell(tmp_path):
    state = tmp_path / "state"
    _stub_night(state)
    rec = json.loads((state / "decisions" / f"{NIGHT}-asr.json").read_text())
    e = R.entry_from_decision(rec, night=NIGHT, model="asr", minutes_used=60.0, hashes={"arms": "c" * 64})
    assert "over budget" in e["issues"] and e["budget"]["over_budget"] is True
    assert e["lineage"].startswith(f"night={NIGHT} model=asr arm=A1-s1 seed=1 data=" + "b" * 12)
    assert "arms=" + "c" * 12 in e["lineage"]
    assert "over budget" in RL.row(e) and "lineage:" in RL.row(e)
