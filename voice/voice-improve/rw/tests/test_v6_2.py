import json
import subprocess
import sys
from pathlib import Path

import pytest

from rw import common as C
from rw import cycle, data as D, judge as J, teacher_voice as TV

ROOT = C.ROOT
GATE = ROOT / "eval" / "sets" / "rw_gate.json"


class FakeSession:
    def __init__(self):
        self.entered = self.exited = 0

    def __call__(self):
        outer = self

        class S:
            def __enter__(s):
                outer.entered += 1
                return s

            def __exit__(s, *a):
                outer.exited += 1
        return S()


def items(n=5):
    return [{"id": f"g{i}", "src": f"so um we should ship it number {i}", "prev": "", "session": "s"} for i in range(n)]


def test_no_origin_label_in_any_judge_prompt(tmp_path):
    seen = []

    def ask(system, user):
        seen.append(system + "\n" + user)
        return "Same meaning.\nKEPT"
    its = items(4)
    outs = {it["id"]: "we should ship it" for it in its}
    r = J.run(C.Steps(tmp_path, "d"), its, outs, ask, None)
    assert len(seen) == 4 and r["meaning_kept"] == 1.0
    for p in seen:
        low = p.lower()
        for w in ("champion", "challenger", "origin", "adapter", "baseline", "base model", "arm", "tuned", "trained"):
            assert w not in low, w


def test_unparsable_is_changed(tmp_path):
    replies = iter(["thinking...\nKEPT", "I am not sure", "KEPT because it is fine", "reason\nchanged.", "reason\nCHANGED"])
    its = items(5)
    outs = {it["id"]: "x y" for it in its}
    r = J.run(C.Steps(tmp_path, "d"), its, outs, lambda s, u: next(replies), None)
    assert r["k"] == 5 and r["k_parsed"] == 3 and r["kept"] == 1
    assert r["meaning_kept"] == pytest.approx(0.2)
    assert J.parse_verdict("") == ("CHANGED", False)


def test_judge_json_keys_and_error_is_changed(tmp_path):
    steps = C.Steps(tmp_path, "d")

    def ask(s, u):
        raise RuntimeError("down")
    its = items(2)
    r = J.run(steps, its, {i["id"]: "a" for i in its}, ask, None)
    d = steps.get("judge")
    assert {"meaning_kept", "n", "k_parsed"} <= set(d) and d["meaning_kept"] == 0.0 and d["k_parsed"] == 0 and r["n"] == 2


def test_time_cap_judges_first_k_and_records_k(tmp_path):
    t = [0.0]

    def clock():
        return t[0]

    def ask(s, u):
        t[0] += 100
        return "ok\nKEPT"
    its = items(10)
    r = J.run(C.Steps(tmp_path, "d"), its, {i["id"]: "a" for i in its}, ask, None, max_seconds=250, clock=clock)
    assert r["status"] == "ok" and r["n"] == 10 and r["k"] == 3 and r["cut"] == "time_cap"


def test_judge_deadline_records_skipped(tmp_path):
    steps = C.Steps(tmp_path, "d")
    its = items(3)
    r = J.run(steps, its, {i["id"]: "a" for i in its}, lambda s, u: "KEPT", None, deadline_ts=10, clock=lambda: 11)
    assert r["status"] == "SKIPPED: deadline" and "meaning_kept" not in r and "judge_meaning_kept" not in steps.get("judge")


def test_judge_writer_session_once_and_closed(tmp_path):
    ses = FakeSession()
    its = items(3)
    J.run(C.Steps(tmp_path, "d"), its, {i["id"]: "a" for i in its}, lambda s, u: "KEPT", ses)
    assert ses.entered == 1 and ses.exited == 1


def test_recorder_and_load_outputs(tmp_path):
    from eval import baseline as B
    its = B.load_json(GATE)["items"][:3]
    p = tmp_path / "o.jsonl"
    rec = J.OutputRecorder(lambda s, u, m: ("some words here", 1.0, 1.0), p)
    for it in its:
        rec("S", B.rw_user_message(it), 50)
    out = J.load_outputs(p, its)
    assert set(out) <= {i["id"] for i in its} and len(out) >= 1


def cand(text, i=0):
    return {"input": text, "prev": "", "utt": f"u{i}", "session": "zz", "hash": C.text_hash(text)}


def test_teacher_drops_target_that_adds_a_word_and_keeps_clean(tmp_path):
    steps = C.Steps(tmp_path, "d")
    good, bad = "so um we should ship the release on friday", "so uh please check the build logs carefully today"

    def ask(system, user):
        if "release" in user:
            return "We should ship the release on Friday."
        return "Please check the build logs carefully today, absolutely."
    ses = FakeSession()
    r = TV.run(steps, [cand(good, 1), cand(bad, 2)], ask, ses, "S")
    rows = [json.loads(l) for l in (steps.dir / "train_rows.jsonl").read_text().splitlines()]
    assert r["kept"] == 1 and r["dropped"]["fidelity"] + r["dropped"]["guard"] == 1
    assert len(rows) == 1 and rows[0]["src"] == "voice" and rows[0]["prompt"][1]["content"] == good
    assert ses.entered == 1 and ses.exited == 1


def test_teacher_zero_candidates_is_valid_and_needs_no_writer(tmp_path):
    ses = FakeSession()
    r = TV.run(C.Steps(tmp_path, "d"), [], lambda s, u: "x", ses, "S")
    assert r["status"] == "ok" and r["kept"] == 0 and ses.entered == 0


def test_teacher_cache_by_input_hash_and_no_session_when_all_cached(tmp_path):
    steps = C.Steps(tmp_path, "d")
    c = [cand("so um we should ship the release on friday")]
    ask = lambda s, u: "We should ship the release on Friday."   # noqa: E731
    TV.run(steps, c, ask, FakeSession(), "S")
    (steps.dir / "train_rows.jsonl").unlink()
    ses, calls = FakeSession(), []
    r = TV.run(steps, c, lambda s, u: calls.append(1) or "zzz", ses, "S")
    assert r["cached"] == 1 and r["kept"] == 1 and not calls and ses.entered == 0


def test_teacher_caps_rows_and_deadline(tmp_path):
    cs = [cand(f"so um we should ship the release number {i} on friday", i) for i in range(6)]
    ask = lambda s, u: u.split("NEW source clause: ")[1].replace("so um ", "").capitalize()   # noqa: E731
    r = TV.run(C.Steps(tmp_path, "a"), cs, ask, None, "S", max_rows=2)
    assert r["kept"] == 2 and r["capped"]
    r = TV.run(C.Steps(tmp_path, "b"), cs, ask, None, "S", deadline_ts=5, clock=lambda: 6)
    assert r["status"] == "SKIPPED: deadline" and r["kept"] == 0


def test_candidates_skip_targets_replay_gate():
    g = json.loads(GATE.read_text())["items"]
    guard = D.gate_guard(GATE)
    joined = [{"utt": "a", "src": "live", "rw": {"input": "so um ship it now"}},
              {"utt": "b", "src": "live", "rw": {"input": "has target here", "target": "x"}},
              {"utt": "c", "src": "replay", "rw": {"input": "replay text here"}},
              {"utt": "d", "src": "live", "rw": {"input": g[0]["src"]}},
              {"utt": "e", "src": "live", "session": g[1]["session"], "rw": {"input": "gate session text"}}]
    assert [c["utt"] for c in TV.candidates(joined, guard, set())] == ["a"]


def test_writer_stopped_only_when_we_started_it(monkeypatch):
    C.add_paths()
    try:
        import tomllib  # noqa: F401
    except ImportError:
        import types
        monkeypatch.setitem(sys.modules, "tomllib", types.ModuleType("tomllib"))
    try:
        from coachlab import pc_stages as PS
    except Exception:
        pytest.skip("coachlab not importable")
    from types import SimpleNamespace
    ctx = SimpleNamespace(cfg={"teacher": {"base_url": "http://x/v1"}}, log=lambda m: None)
    runs = []
    monkeypatch.setattr(PS.subprocess, "run", lambda cmd, **k: runs.append(cmd[0]))
    monkeypatch.setattr(PS.time, "sleep", lambda s: None)
    monkeypatch.setattr(PS, "writer_up", lambda url: True)
    with PS.Writer(ctx):
        pass
    assert runs == []
    state = iter([False, True])
    monkeypatch.setattr(PS, "writer_up", lambda url: next(state))
    with PS.Writer(ctx):
        pass
    assert len(runs) == 2 and runs[0].endswith("schtasks.exe") and runs[1].endswith("powershell.exe")


def test_dry_run_lists_all_steps_in_order():
    r = subprocess.run([sys.executable, str(ROOT / "rw" / "cycle.py"), "--night", "1", "--dry-run"], capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0
    pos = [r.stdout.index(f". {s} ->") for s in ("data", "teacher", "train", "evalgen", "judge", "decision")]
    assert pos == sorted(pos)


def test_cycle_no_candidate_when_train_fails_and_judge_not_run(tmp_path):
    order = []
    hooks = {"data": lambda st: (st.dir.mkdir(parents=True, exist_ok=True), (st.dir / "train_rows.jsonl").write_text(""),
                                 order.append("data"), {"coach": 0, "voice": 0, "synthetic": 0, "total": 0})[-1],
             "teacher": lambda st: (order.append("teacher"), {"status": "ok", "kept": 0})[1],
             "train": lambda st, rows: (order.append("train"), {"status": "SKIPPED: deadline"})[1],
             "evalgen": lambda st, tr: (order.append("evalgen"), {"status": "SKIPPED: no adapter"})[1],
             "judge": lambda st, ev: (order.append("judge"), {"status": "SKIPPED: evalgen SKIPPED: no adapter"})[1]}
    r = cycle.run(1, None, tmp_path, date="20261123", hooks=hooks)
    assert order == ["data", "teacher", "train", "evalgen", "judge"] and r["verdict"] == "no_candidate"
    dec = json.loads((tmp_path / "decisions" / "20261123-rw.json").read_text())
    assert dec["promote_enabled"] is False
