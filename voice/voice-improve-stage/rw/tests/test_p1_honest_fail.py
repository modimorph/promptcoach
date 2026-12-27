import json

from autopilot import morning_report as MR
from rw import common as C, cycle, evalgen as E
from rw.tests.test_n2_night_guards import _hooks

ITEMS = [{"id": f"i{k}", "src": "hello there how are you", "session": "s"} for k in range(10)]


def _boom(*a):
    raise RuntimeError("server down")


def _ok(system, user, max_tokens):
    return "hello there how are you", 5.0, 5.0


def _gate(tmp_path):
    p = tmp_path / "gate.json"
    p.write_text(json.dumps({"items": ITEMS}))
    return p


def _run_ev(tmp_path, ch, cp):
    steps = C.Steps(tmp_path / "st", "20261124")
    steps.dir.mkdir(parents=True, exist_ok=True)
    return E.run(steps, {"status": "ok", "adapter": "x"}, _gate(tmp_path), None, None, calls={"champion": ch, "challenger": cp})


def test_all_errors_is_status_error_not_complete(tmp_path):
    ev = _run_ev(tmp_path, _boom, _boom)
    assert ev["status"] == "error" and ev["complete"] is False and ev["smoke_passed"] is False
    assert ev["error_arms"] == ["champion", "challenger"]


def test_one_arm_over_ten_percent_is_error(tmp_path):
    ev = _run_ev(tmp_path, _ok, _boom)
    assert ev["status"] == "error" and ev["error_arms"] == ["challenger"]


def test_zero_errors_stays_ok(tmp_path):
    ev = _run_ev(tmp_path, _ok, _ok)
    assert ev["status"] == "ok" and ev["complete"] is True and ev["champion"]["errors"] == 0


def test_cycle_main_returns_3_on_error_verdict(tmp_path, monkeypatch):
    monkeypatch.setattr(cycle, "run", lambda *a, **k: {"ran": ["decision"], "verdict": "error", "date": "d"})
    assert cycle.main(["--night", "3", "--state-dir", str(tmp_path), "--date", "20261124"]) == 3
    monkeypatch.setattr(cycle, "run", lambda *a, **k: {"ran": ["decision"], "verdict": "would_not", "date": "d"})
    assert cycle.main(["--night", "3", "--state-dir", str(tmp_path), "--date", "20261124"]) == 0


def test_decision_file_verdict_error_and_report_line(tmp_path):
    from rw import decision as DC
    steps = C.Steps(tmp_path, "20261124")
    steps.dir.mkdir(parents=True, exist_ok=True)
    steps.put("train", {"status": "ok", "adapter": "a"})
    steps.put("evalgen", _run_ev(tmp_path, _boom, _boom))
    rec = DC.decide(steps, 3, tmp_path)
    assert rec["verdict"] == "error"
    d = json.loads((tmp_path / "decisions" / "20261124-rw.json").read_text())
    assert d["verdict"] == "error"
    assert "error" in MR.cycle_line("rw", json.dumps(d))


def test_decision_with_zero_errors_is_still_would_not_or_promote(tmp_path):
    from rw import decision as DC
    steps = C.Steps(tmp_path, "20261124")
    steps.dir.mkdir(parents=True, exist_ok=True)
    steps.put("train", {"status": "ok", "adapter": "a"})
    steps.put("evalgen", _run_ev(tmp_path, _ok, _ok))
    assert DC.decide(steps, 3, tmp_path)["verdict"] in ("would_not", "would_promote")
