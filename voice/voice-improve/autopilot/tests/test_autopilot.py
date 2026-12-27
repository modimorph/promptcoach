import datetime as dt
import json
import sys
from pathlib import Path

import pytest

AP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AP)); sys.path.insert(0, str(AP.parent / "ops"))
import vi_autopilot as V
import watchdog as W
import live_check as LC

NOW = dt.datetime(2026, 11, 23, 9, 15)
TOML = """
[[brief]]
id = "A"
section = "A"
model = "sonnet"
kind = "build"
deps = []
owns = ["src/a.py"]
tests = []
check = ["true"]

[[brief]]
id = "B"
section = "B"
model = "opus"
kind = "design"
deps = ["A"]
owns = ["src/b.py"]
check = ["true"]

[[brief]]
id = "Z"
section = "Z"
model = "sonnet"
kind = "build"
deps = []
owns = ["src/z.py"]
check = ["true"]
needs_owner = true
"""
MD = "## A. First (Sonnet)\n\nDo A.\n\n---\n\n## B. Second (Opus)\n\nDo B.\n\n---\n\n## Rules block (x)\n\n> **Rules.** R1 none.\n\n---\n"


class R:
    def __init__(self, rc=0, out=""):
        self.returncode, self.stdout = rc, out


def mk(tmp_path):
    t = tmp_path / "vi"
    (t / "autopilot").mkdir(parents=True); (t / "src").mkdir()
    (t / "autopilot" / "briefs.toml").write_text(TOML)
    (t / "src" / "a.py").write_text("old a\n"); (t / "src" / "other.py").write_text("keep\n")
    return t


def deps(t, **over):
    d = dict(tree=t, kill=t / "AUTOPILOT_OFF", clock=lambda n: (True, "ok"), pc_up=lambda: (True, "pc HEALTHY"),
             tier=lambda: "GREEN", md=MD, push=lambda: (True, "pushed"), dry_run=lambda: (True, "dry ok"),
             queue_idle=lambda: (True, "idle"), now_fn=lambda: NOW,
             checks=lambda b: [{"cmd": "true", "rc": 0, "tail": [""]}], tg=lambda m, dry=False: "sent")
    d.update(over)
    return d


def worker_writing(t, rel, text="new\n", rc=0, models=None):
    def w(model, prompt, dirs, outdir):
        if models is not None:
            models.append(model)
        (t / rel).write_text(text)
        return rc, {"is_error": False}
    return w


def _briefs(tmp_path):
    p = tmp_path / "b.toml"; p.write_text(TOML)
    return V.load_toml(p)["brief"]


def test_pick(tmp_path):
    b = _briefs(tmp_path)
    assert V.pick(b, {"briefs": {}})[0]["id"] == "A"
    assert V.pick(b, {"briefs": {"A": {"status": "done"}}})[0]["id"] == "B"
    assert V.pick(b, {"briefs": {"A": {"status": "done"}, "B": {"status": "parked"}}})[0] is None
    assert V.pick(b, {"briefs": {"A": {"status": "parked"}}})[0] is None


def test_kill_switch_stops_everything(tmp_path):
    t = mk(tmp_path); (t / "AUTOPILOT_OFF").write_text("x")
    called = []
    out = V.run_slot(NOW, deps=deps(t, worker=lambda *a: called.append(1) or (0, {})))
    assert out["action"].startswith("stopped: kill") and not called


def test_freeze_pc_down_red_cap(tmp_path):
    t = mk(tmp_path)
    assert V.gate_clock(dt.datetime(2026, 11, 23, 17, 0))[0] is False
    assert V.gate_clock(dt.datetime(2026, 11, 23, 16, 59))[0] is True
    assert V.gate_clock(dt.datetime(2026, 11, 23, 3, 0))[0] is False
    assert V.gate_clock(dt.datetime(2026, 11, 23, 7, 59))[0] is False
    assert V.run_slot(NOW, deps=deps(t, clock=lambda n: (False, "late")))["action"] == "stopped: code freeze"
    assert V.run_slot(NOW, deps=deps(t, pc_up=lambda: (False, "pc DOWN")))["action"] == "stopped: PC down"
    msgs = []
    assert V.run_slot(NOW, deps=deps(t, tier=lambda: "RED", tg=lambda m, dry=False: msgs.append(m)))["action"] == "stopped: budget RED" and msgs
    V.save_state({"briefs": {}, "daily": {NOW.strftime("%Y-%m-%d"): 3}}, t / "autopilot" / "state.json")
    assert V.run_slot(NOW, deps=deps(t))["action"] == "stopped: daily cap"


def test_amber_blocks_opus_for_build_only():
    assert V.effective_model({"model": "opus", "kind": "build"}, "AMBER", 1)[0] == "sonnet"
    assert V.effective_model({"model": "opus", "kind": "design"}, "AMBER", 1)[0] == "opus"
    assert V.effective_model({"model": "sonnet", "kind": "build"}, "AMBER", 2)[0] == "sonnet"
    assert V.effective_model({"model": "sonnet", "kind": "build"}, "GREEN", 2)[0] == "opus"
    assert V.effective_model({"model": "sonnet", "kind": "build"}, "RED", 1)[0] is None


def test_pass_marks_done_and_pushes(tmp_path):
    t = mk(tmp_path); pushed = []
    out = V.run_slot(NOW, deps=deps(t, worker=worker_writing(t, "src/a.py"), push=lambda: pushed.append(1) or (True, "ok")))
    st = V.load_state(t / "autopilot" / "state.json")
    assert out["action"] == "passed" and st["briefs"]["A"]["status"] == "done" and pushed
    assert (t / "src" / "a.py").read_text() == "new\n"


def test_failed_check_restores_snapshot_and_retries_one_tier_up_then_parks(tmp_path):
    t = mk(tmp_path); models = []; msgs = []
    bad = lambda b: [{"cmd": "pytest x", "rc": 1, "tail": ["1 failed"]}]
    d = deps(t, worker=worker_writing(t, "src/a.py", "broken\n", models=models), checks=bad, tg=lambda m, dry=False: msgs.append(m))
    o1 = V.run_slot(NOW, deps=d)
    assert o1["action"].startswith("failed, restored") and (t / "src" / "a.py").read_text() == "old a\n"
    o2 = V.run_slot(NOW, deps=d)
    assert o2["action"] == "parked" and models == ["sonnet", "opus"] and msgs and "PARKED" in msgs[0]
    assert (t / "src" / "a.py").read_text() == "old a\n"
    assert V.pick(V.load_toml(t / "autopilot" / "briefs.toml")["brief"], V.load_state(t / "autopilot" / "state.json"))[0] is None


def test_restore_deletes_added_files_and_reverts_edits(tmp_path):
    t = mk(tmp_path)
    def w(model, prompt, dirs, outdir):
        (t / "src" / "a.py").write_text("changed\n"); (t / "src" / "a_new.py").write_text("new file\n"); return 0, {}
    V.run_slot(NOW, deps=deps(t, worker=w, checks=lambda b: [{"cmd": "x", "rc": 1, "tail": [""]}]))
    assert (t / "src" / "a.py").read_text() == "old a\n" and not (t / "src" / "a_new.py").exists()


def test_edit_outside_owned_files_fails_even_when_tests_pass(tmp_path):
    t = mk(tmp_path)
    out = V.run_slot(NOW, deps=deps(t, worker=worker_writing(t, "src/other.py", "tampered\n")))
    assert out["action"].startswith("failed") and (t / "src" / "other.py").read_text() == "keep\n"
    chk = json.loads(next((t / "autopilot" / "runs").rglob("checks.json")).read_text())
    assert chk["violations"] == ["src/other.py"]


def test_worker_nonzero_rc_fails(tmp_path):
    t = mk(tmp_path)
    assert V.run_slot(NOW, deps=deps(t, worker=worker_writing(t, "src/a.py", rc=124)))["action"].startswith("failed")


def test_push_failure_is_retried_next_slot(tmp_path):
    t = mk(tmp_path); n = {"c": 0}
    def push():
        n["c"] += 1
        return (n["c"] > 1, "unreachable" if n["c"] == 1 else "ok")
    V.run_slot(NOW, deps=deps(t, worker=worker_writing(t, "src/a.py"), push=push))
    assert V.load_state(t / "autopilot" / "state.json")["briefs"]["A"]["needs_push"] is True
    V.run_slot(NOW, deps=deps(t, worker=worker_writing(t, "src/b.py", "b\n"), push=push))
    assert not V.load_state(t / "autopilot" / "state.json")["briefs"]["A"].get("needs_push")


def test_serving_brief_waits_for_quiet_minutes(tmp_path):
    t = mk(tmp_path)
    (t / "autopilot" / "briefs.toml").write_text(TOML.replace('check = ["true"]\n\n[[brief]]\nid = "B"', 'check = ["true"]\nserving = true\n\n[[brief]]\nid = "B"', 1))
    pushed = []
    out = V.run_slot(NOW, deps=deps(t, worker=worker_writing(t, "src/a.py"), live_quiet=lambda: (False, "live.flag 120 s old"), push=lambda: pushed.append(1) or (True, "")))
    assert out["action"].startswith("passed, deploy waits") and not pushed


def test_brief_without_check_never_passes():
    rows = V.run_checks({"tests": [], "check": []})
    assert rows[0]["rc"] == 1


def test_dry_run_changes_nothing(tmp_path, capsys):
    t = mk(tmp_path)
    out = V.run_slot(NOW, dry=True, deps=deps(t))
    assert out["action"].startswith("dry run") and "--allowedTools" in out["cmd"] and not (t / "autopilot" / "state.json").exists()


def test_brief_text_and_rules():
    assert V.brief_text("A", MD).startswith("## A.") and "Do B" not in V.brief_text("A", MD)
    p = V.build_prompt({"section": "B", "note": "n"}, MD)
    assert "Do B" in p and "R1 none" in p and "AUTOPILOT NOTES" in p and "Brief note: n" in p


def test_real_briefs_toml_matches_build_briefs_md():
    briefs = V.load_toml(AP / "briefs.toml")["brief"]
    ids = [b["id"] for b in briefs]
    assert len(ids) == len(set(ids))
    for b in briefs:
        assert "## " + b["section"] + ". " in V.BRIEFS_MD.read_text()
        assert V.build_prompt(b).count("R1") >= 1
        assert b.get("tests") or b.get("check"), b["id"]
        assert all(d in ids or d in ("V1", "V2", "V3a", "V5", "V11a") for d in b.get("deps", []))


def test_watchdog_decide():
    n = 100000.0
    assert W.decide(n, n - 60, None, 0, False, True, None)[0] == "ok"
    assert W.decide(n, n - 25 * 60, None, 0, False, True, None)[0] == "alert"
    assert W.decide(n, n - 25 * 60, None, 90, False, True, None)[0] == "ok"
    assert W.decide(n, n - 25 * 60, 120, 0, False, True, None)[0] == "quiet"
    assert W.decide(n, n - 25 * 60, None, 0, False, True, n - 600)[0] == "quiet"
    assert W.decide(n, n - 25 * 60, None, 0, True, True, None)[0] == "ok"
    assert W.decide(n, n - 25 * 60, None, 0, False, False, None)[0] == "ok"


def test_live_check_rollback_rule():
    now = 1_000_000.0; promo = now - 4 * 3600
    base = [{"ts": promo - 3600 * i, "guard_fail": 0, "p90_ms": 240} for i in range(1, 60)]
    ok = base + [{"ts": promo + 60 * i, "guard_fail": 0, "p90_ms": 245} for i in range(30)]
    worse = base + [{"ts": promo + 60 * i, "guard_fail": 1 if i % 5 == 0 else 0, "p90_ms": 245} for i in range(30)]
    slow = base + [{"ts": promo + 60 * i, "guard_fail": 0, "p90_ms": 300} for i in range(30)]
    assert LC.evaluate(promo, ok, now)[0] == "ok"
    assert LC.evaluate(promo, worse, now)[0] == "worse"
    assert LC.evaluate(promo, slow, now)[0] == "worse"
    assert LC.evaluate(promo, base, now)[0] == "nodata"


def test_live_check_calls_rollback_when_worse(tmp_path, capsys):
    now = 1_000_000.0; promo = now - 4 * 3600
    led = tmp_path / "l.jsonl"; led.write_text(json.dumps({"ts": promo, "model": "rw", "id": "p1"}) + "\n")
    tel = tmp_path / "t.jsonl"
    rows = [{"ts": promo - 3600 * i, "guard_fail": 0, "p90_ms": 240} for i in range(1, 60)] + [{"ts": promo + 60 * i, "guard_fail": 1, "p90_ms": 400} for i in range(30)]
    tel.write_text("\n".join(json.dumps(r) for r in rows))
    LC.main(["--dry-run", "--now", str(now), "--ledger", str(led), "--telemetry", str(tel)])
    out = capsys.readouterr().out
    assert "worse" in out and "would call promote.py --rollback" in out


def test_morning_report_compose(tmp_path):
    import morning_report as M
    b = _briefs(tmp_path)
    night = json.dumps({"period": "20261122", "finished": True, "done": {"a": {}, "b": {"failed": True}, "c": {"budget_end": True}}, "live_pause_min": 12.5})
    txt = M.compose(NOW, night, {"briefs": {"A": {"status": "done"}}}, b, killed=True)
    assert "finished" in txt and "failed: b" in txt and "budget ended: c" in txt and "OFF (AUTOPILOT_OFF)" in txt
    assert "builds today (up to 3): B" in txt and "waiting on you: Z" in txt and "the user, 10 min today" in txt
    assert "no queue state" in M.compose(NOW, None, {"briefs": {}}, b, killed=False)


def test_rev_worker_has_no_pc_access_and_is_sandboxed():
    cmd = V.worker_cmd("sonnet", [])
    allowed = cmd[cmd.index("--allowedTools") + 1]; denied = cmd[cmd.index("--disallowedTools") + 1]
    assert "ssh" not in allowed and "scp" not in allowed
    st = json.loads(cmd[cmd.index("--settings") + 1])["sandbox"]
    assert st["enabled"] and st["allowUnsandboxedCommands"] is False
    for r in ("autopilot", "data", "state", "eval/locked", "config.toml", "ops/mic_state"):
        assert str(V.TREE / r) in st["filesystem"]["denyWrite"]
    assert f"Edit(/{V.TREE / 'autopilot'}/**)" in denied and f"Read(/{V.TREE / 'eval' / 'locked'}/**)" in denied


def test_rev_background_writes_do_not_fail_or_get_reverted(tmp_path):
    t = mk(tmp_path); (t / "ops" / "mic_state").mkdir(parents=True); (t / "ops" / "mic_state" / "state.json").write_text("v1")
    def w(model, prompt, dirs, outdir):
        (t / "src" / "a.py").write_text("new\n"); (t / "ops" / "mic_state" / "state.json").write_text("v2")
        (t / "ops" / "mic_state" / "new.part").write_text("x"); return 0, {}
    out = V.run_slot(NOW, deps=deps(t, worker=w))
    assert out["action"] == "passed"
    def w2(model, prompt, dirs, outdir):
        (t / "ops" / "mic_state" / "state.json").write_text("v3"); return 1, {}
    out2 = V.run_slot(NOW, deps=deps(t, worker=w2))
    assert out2["action"].startswith("failed") and (t / "ops" / "mic_state" / "state.json").read_text() == "v3"
    assert (t / "ops" / "mic_state" / "new.part").exists()


def test_rev_worker_edit_of_autopilot_is_a_violation_and_is_restored_with_a_copy(tmp_path):
    t = mk(tmp_path); (t / "autopilot" / "checks").mkdir(); (t / "autopilot" / "checks" / "c.sh").write_text("exit 1\n")
    def w(model, prompt, dirs, outdir):
        (t / "src" / "a.py").write_text("new\n"); (t / "autopilot" / "checks" / "c.sh").write_text("exit 0\n"); return 0, {}
    out = V.run_slot(NOW, deps=deps(t, worker=w))
    assert out["action"].startswith("failed") and (t / "autopilot" / "checks" / "c.sh").read_text() == "exit 1\n"
    kept = list((t / "autopilot" / "runs").rglob("preserved/**/c.sh"))
    assert kept and kept[0].read_text() == "exit 0\n"


def test_rev_no_push_after_freeze_or_while_queue_runs(tmp_path):
    t = mk(tmp_path); pushed = []
    late = dt.datetime(2026, 11, 23, 17, 5)
    V.run_slot(NOW, deps=deps(t, worker=worker_writing(t, "src/a.py"), now_fn=lambda: late, push=lambda: pushed.append(1) or (True, "")))
    assert not pushed and V.load_state(t / "autopilot" / "state.json")["briefs"]["A"]["needs_push"] is True
    V.run_slot(NOW, deps=deps(t, worker=worker_writing(t, "src/b.py", "b\n"), queue_idle=lambda: (False, "running"),
                              push=lambda: pushed.append(1) or (True, "")))
    assert not pushed


def test_rev_retry_push_of_serving_brief_waits_for_quiet_and_awaiting_is_not_rerun(tmp_path):
    t = mk(tmp_path)
    (t / "autopilot" / "briefs.toml").write_text(TOML.replace('check = ["true"]\n\n[[brief]]\nid = "B"', 'check = ["true"]\nserving = true\n\n[[brief]]\nid = "B"', 1))
    pushed, runs = [], []
    loud = lambda: (False, "live.flag 30 s old")
    V.run_slot(NOW, deps=deps(t, worker=worker_writing(t, "src/a.py"), live_quiet=loud, push=lambda: pushed.append(1) or (True, "")))
    st = V.load_state(t / "autopilot" / "state.json")
    assert st["briefs"]["A"]["status"] == "awaiting_deploy" and not pushed
    def w(model, prompt, dirs, outdir):
        runs.append(prompt); (t / "src" / "b.py").write_text("b\n"); return 0, {}
    V.run_slot(NOW, deps=deps(t, worker=w, live_quiet=loud, push=lambda: pushed.append(1) or (True, "")))
    assert not pushed and not runs
    V.run_slot(NOW, deps=deps(t, worker=w, live_quiet=lambda: (True, "quiet"), push=lambda: pushed.append(1) or (True, "")))
    assert pushed and V.load_state(t / "autopilot" / "state.json")["briefs"]["A"]["status"] == "done"


def test_rev_gonogo_outside_window_does_nothing(monkeypatch):
    called = []
    monkeypatch.setattr(V, "pc_dry_run", lambda: called.append(1) or (True, ""))
    monkeypatch.setattr(V, "pc_queue_idle", lambda: called.append(2) or (True, ""))
    assert V.gonogo(False, dt.datetime(2026, 11, 23, 17, 58)) == 0 and not called
    assert V.gonogo(False, dt.datetime(2026, 11, 23, 3, 0)) == 0 and not called


def test_rev_checks_use_python_with_pytest():
    rows = V.run_checks({"check": ["python3 -c 'import pytest'"]})
    assert rows[0]["rc"] == 0


DRY_OK = """2026-11-23 12:20:13 +0300 dry run requested (flag consumed)
2026-11-23T18:00:00+03:00 start rw_cycle
2026-11-23T18:10:00+03:00 done rw_cycle
2026-11-23T23:31:00+03:00 queue finished
2026-11-23 12:20:13 +0300 finished
2026-11-23 12:20:13 +0300 == after-run step (power/after_run.py --dry-run)
2026-11-23T12:20:15+03:00 [dry] check 1 shutdown enabled: FAIL - [shutdown] enabled = False
2026-11-23T12:20:15+03:00 [dry] after_run end: no_shutdown
2026-11-23 12:20:15 +0300 after-run rc=0
"""


def test_dry_run_verdict_reads_whole_log():
    assert V.dry_run_verdict(DRY_OK) == (True, True, "dry run: queue finished")
    assert V.dry_run_verdict(DRY_OK.split("2026-11-23 12:20:13 +0300 == after-run")[0])[0] is False
    bad = DRY_OK.replace("done rw_cycle", "FAIL rw_cycle: RuntimeError: rw_cycle exit code 1")
    ended, ok, why = V.dry_run_verdict(bad)
    assert ended and not ok and "FAIL rw_cycle" in why
    nofin = DRY_OK.replace("queue finished", "stop before coach_asr: deadline")
    assert V.dry_run_verdict(nofin)[1] is False
