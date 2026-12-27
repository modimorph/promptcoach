import json
import subprocess
import sys
from pathlib import Path

import pytest

from rw import common as C
from rw import cycle, data as D, decision as DC, evalgen as E, train_cycle as T
from rw.rank_guard import check_rank

ROOT = C.ROOT
GATE = ROOT / "eval" / "sets" / "rw_gate.json"
TC = {"base_model": "x", "lora_r": 16, "lora_alpha": 32, "lr": 1e-4, "max_steps": 300, "batch_size": 8, "grad_accum": 2,
      "max_len": 1024, "min_rows": {"sft": 5}}


def chat(inp, out):
    return {"prompt": [{"role": "system", "content": "S"}, {"role": "user", "content": inp}],
            "completion": [{"role": "assistant", "content": out}], "src": "teacher"}


def gate_items():
    return json.loads(GATE.read_text())["items"]


def test_rows_tagged_and_gate_dropped(tmp_path):
    g = gate_items()
    guard = D.gate_guard(GATE)
    coach = [chat(f"coach text number {i}", f"out {i}") for i in range(6)] + [chat(g[0]["src"], "leak")]
    voice = [{"input": f"voice text {i}", "target": f"t {i}", "utt": f"u{i}", "session": "zz"} for i in range(4)]
    voice += [{"input": "something", "target": "t", "utt": "ug", "session": g[1]["session"]}]
    voice += [{"input": g[2]["raw"], "target": "t", "utt": "uh", "session": "zz"}]
    rows, info = D.build(coach, voice, guard, "S")
    assert {r["src"] for r in rows} == {"coach", "voice"}
    assert info["coach"] == 6 and info["voice"] == 4 and info["synthetic"] == 0
    assert info["dropped_gate"] == 3
    gh = guard["hashes"]
    assert all(C.text_hash(D.row_input(r)) not in gh for r in rows)


def test_locked_id_list_dropped(tmp_path):
    lf = tmp_path / "locked.txt"
    lf.write_text("u1\n")
    guard = D.gate_guard(GATE, str(lf))
    voice = [{"input": "a b c", "target": "t", "utt": "u1", "session": "q"}, {"input": "d e f", "target": "t", "utt": "u2", "session": "q"}]
    rows, info = D.build([], voice, guard, "S")
    assert info["voice"] == 1 and info["dropped_locked"] == 1


def test_voice_rows_need_target_and_skip_replay():
    joined = [{"utt": "a", "src": "live", "rw": {"input": "x y", "target": "x"}},
              {"utt": "b", "src": "live", "rw": {"input": "x y", "output": "x"}},
              {"utt": "c", "src": "replay", "rw": {"input": "x y", "target": "x"}}]
    assert [r["utt"] for r in D.voice_rows(joined)] == ["a"]


def test_data_run_writes_json_inputs_only(tmp_path):
    steps = C.Steps(tmp_path, "20261123")
    info = D.run(steps, GATE, tmp_path, coach=[chat("one two three", "one two")], voice=[], system="S")
    assert info["coach"] == 1 and info["voice"] == 0 and info["synthetic"] == 0 and len(info["data_hash"]) == 16
    assert (steps.dir / "train_rows.jsonl").exists()


def test_rank_4_refused_16_accepted():
    with pytest.raises(ValueError):
        check_rank(4)
    assert check_rank(16) == 16
    with pytest.raises(ValueError):
        T.train([chat("a b c", "a")] * 10, Path("."), TC, None, rank=4, free_mb=lambda: 9000, engine=lambda *a: {})
    with pytest.raises(ValueError):
        T.train([chat("a b c", "a")] * 10, Path("."), dict(TC, lora_r=4), None, free_mb=lambda: 9000, engine=lambda *a: {})
    r = T.train([chat("a b c", "a")] * 10, Path("."), TC, None, free_mb=lambda: 9000,
                engine=lambda rows, d, tc, steps, rank, dl: {"steps_done": steps, "adapter": "A", "peak_vram_mb": 5000})
    assert r["status"] == "ok" and r["rank"] == 16 and r["qlora"] is True and r["peak_vram_mb"] == 5000


def test_vram_preflight_skips():
    called = []
    r = T.train([chat("a b c", "a")] * 10, Path("."), TC, None, free_mb=lambda: 5999, engine=lambda *a: called.append(1))
    assert r["status"] == "SKIPPED: vram" and not called
    r = T.train([chat("a b c", "a")] * 10, Path("."), TC, None, free_mb=lambda: 6000, engine=lambda *a: {"steps_done": 1})
    assert r["status"] == "ok"


def test_deadline_skips():
    r = T.train([chat("a b c", "a")] * 10, Path("."), TC, 100.0, clock=lambda: 200.0, free_mb=lambda: 9000, engine=lambda *a: 1 / 0)
    assert r["status"] == "SKIPPED: deadline"
    r = T.train([chat("a b c", "a")] * 10, Path("."), TC, 1e12, free_mb=lambda: 9000,
                engine=lambda *a: {"steps_done": 3, "stopped_by_deadline": True})
    assert r["status"] == "SKIPPED: deadline"


def test_steps_and_newest_checkpoint(tmp_path):
    assert T.plan_steps(64, TC, None) == 8
    assert T.plan_steps(64, TC, 5) == 5
    assert T.plan_steps(100000, TC, None) == 300
    for n in (50, 100, 150):
        (tmp_path / f"checkpoint-{n}").mkdir()
    assert T.newest_checkpoint(tmp_path).name == "checkpoint-150"
    assert T.newest_checkpoint(tmp_path / "none") is None


def stub_call(guard_bad: bool):
    def call(system, user, max_tokens):
        src = user.split("NEW source clause: ", 1)[1]
        return (src if not guard_bad else "", 5.0, 5.0)
    return call


def fake_eval(champ_guard=0.1, chall_guard=0.05, fid=0.0, formal=0, status="ok"):
    mk = lambda g, f, fw: {"n": 94, "guard_fail_rate": g, "fidelity_violation_rate": f, "formal_words": fw, "compute_p90_ms": "not measured"}
    return {"status": status, "champion": mk(champ_guard, fid, 0), "challenger": mk(chall_guard, fid, formal)}


def test_evalgen_stub_scores_and_resumes(tmp_path):
    steps = C.Steps(tmp_path, "20261123")
    steps.dir.mkdir(parents=True)
    tr = {"status": "ok", "adapter": "A"}
    n = {"c": 0}

    def counting(system, user, mt):
        n["c"] += 1
        return stub_call(False)(system, user, mt)
    out = E.run(steps, tr, GATE, 4, None, calls={"champion": counting, "challenger": stub_call(True)})
    assert out["status"] == "ok" and out["n_items"] == 4 and n["c"] == 4
    assert out["champion"]["n"] == 4 and out["challenger"]["guard_fail_rate"] == 1.0
    assert out["compute_p90_ms"] == "not measured" and out["champion"]["compute_p90_ms"] == "not measured"
    E.run(steps, tr, GATE, 4, None, calls={"champion": counting, "challenger": stub_call(True)})
    assert n["c"] == 4
    assert E.run(steps, {"status": "SKIPPED: vram"}, GATE, 4, None)["status"] == "SKIPPED: no adapter"


def make_hooks(counter, ev):
    def data(steps):
        counter["data"] += 1
        (steps.dir / "train_rows.jsonl").write_text(json.dumps(chat("a b c", "a")) + "\n")
        return {"coach": 5, "voice": 2, "synthetic": 0}

    def train(steps, rows):
        counter["train"] += 1
        return {"status": "ok", "adapter": "A", "steps_done": 10, "steps_planned": 10, "minutes": 1.5, "peak_vram_mb": 5000, "rank": 16, "qlora": True, "rows": len(rows)}

    def evalgen(steps, tr):
        counter["evalgen"] += 1
        return ev
    return {"data": data, "train": train, "evalgen": evalgen}


def put_judge(tmp_path, v):
    d = tmp_path / "rw" / "20261123"
    d.mkdir(parents=True, exist_ok=True)
    (d / "judge.json").write_text(json.dumps({"judge_meaning_kept": v}))


def decision_file(tmp_path):
    return json.loads((tmp_path / "decisions" / "20261123-rw.json").read_text())


def test_pass_writes_decision(tmp_path):
    put_judge(tmp_path, 0.99)
    cycle.run(2, None, tmp_path, date="20261123", hooks=make_hooks({"data": 0, "train": 0, "evalgen": 0}, fake_eval()))
    d = decision_file(tmp_path)
    assert d["verdict"] == "would_promote" and d["failing"] == [] and d["promote_enabled"] is False
    assert d["data"] == {"coach": 5, "voice": 2, "synthetic": 0} and d["night"] == 2
    assert d["primary"] == "pending: no A/B labels"
    names = {v["name"]: v for v in d["vetoes"]}
    assert names["guard_fail_rate"]["pass"] is True and names["compute_p90_ms"]["value"] == "not measured" and names["compute_p90_ms"]["pass"] is None
    assert d["train"]["peak_vram_mb"] == 5000 and d["gate_raw"]["model"] == "rewriter"


def test_fail_writes_decision(tmp_path):
    put_judge(tmp_path, 0.99)
    cycle.run(2, None, tmp_path, date="20261123", hooks=make_hooks({"data": 0, "train": 0, "evalgen": 0}, fake_eval(champ_guard=0.05, chall_guard=0.2)))
    d = decision_file(tmp_path)
    assert d["verdict"] == "would_not" and "veto:guard_fail_rate" in d["failing"]
    assert d["promote_enabled"] is False


def test_formal_words_and_judge_block(tmp_path):
    put_judge(tmp_path, 0.99)
    cycle.run(2, None, tmp_path, date="20261123", hooks=make_hooks({"data": 0, "train": 0, "evalgen": 0}, fake_eval(formal=2)))
    assert "veto:formal_words" in decision_file(tmp_path)["failing"]
    t2 = tmp_path / "b"
    put_judge(t2, 0.90)
    cycle.run(2, None, t2, date="20261123", hooks=make_hooks({"data": 0, "train": 0, "evalgen": 0}, fake_eval()))
    assert decision_file(t2)["verdict"] == "would_not"


def test_judge_not_run_never_promotes(tmp_path):
    cycle.run(2, None, tmp_path, date="20261123", hooks=make_hooks({"data": 0, "train": 0, "evalgen": 0}, fake_eval()))
    d = decision_file(tmp_path)
    assert d["verdict"] == "would_not" and any("judge" in f for f in d["failing"])


def test_no_candidate_when_train_skipped_and_retry_on_resume(tmp_path):
    cnt = {"data": 0, "train": 0, "evalgen": 0}
    h = make_hooks(cnt, fake_eval())
    h["train"] = lambda steps, rows: (cnt.__setitem__("train", cnt["train"] + 1) or {"status": "SKIPPED: vram", "rows": len(rows)})
    cycle.run(2, None, tmp_path, date="20261123", hooks=h)
    d = decision_file(tmp_path)
    assert d["verdict"] == "no_candidate" and d["failing"][0] == "train:SKIPPED: vram"
    assert d["promote_enabled"] is False
    put_judge(tmp_path, 0.99)
    cycle.run(2, None, tmp_path, date="20261123", hooks=make_hooks(cnt, fake_eval()))
    assert cnt["train"] == 2 and cnt["data"] == 1
    assert decision_file(tmp_path)["verdict"] == "would_promote"


def test_resume_skips_finished_steps(tmp_path):
    cnt = {"data": 0, "train": 0, "evalgen": 0}
    cycle.run(2, None, tmp_path, date="20261123", hooks=make_hooks(cnt, fake_eval()))
    assert cnt == {"data": 1, "train": 1, "evalgen": 1}
    r = cycle.run(2, None, tmp_path, date="20261123", hooks=make_hooks(cnt, fake_eval()))
    assert cnt == {"data": 1, "train": 1, "evalgen": 1} and r["ran"] == ["decision"]
    for s in ("data", "train", "evalgen", "decision"):
        assert (tmp_path / "rw" / "20261123" / f"{s}.json").exists()


def test_no_import_path_reaches_promote():
    code = ("import sys; sys.path.insert(0, %r)\n"
            "import rw.cycle, rw.data, rw.decision, rw.evalgen, rw.train_cycle, rw.rank_guard\n"
            "import rw.decision as d; from eval import gate\n"
            "bad=[m for m in sys.modules if 'promote' in m.lower()]\n"
            "print(bad)\nsys.exit(1 if bad else 0)\n") % str(ROOT)
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    import ast
    for f in (ROOT / "rw").glob("*.py"):
        if f.name == "test_rw.py":
            continue
        for node in ast.walk(ast.parse(f.read_text())):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                    ([node.module or ""] + [a.name for a in node.names]) if isinstance(node, ast.ImportFrom) else []
            assert not any("promote" in n.lower() for n in names), f.name


def test_dry_run_exit_zero(tmp_path):
    r = subprocess.run([sys.executable, str(ROOT / "rw" / "cycle.py"), "--dry-run", "--night", "2", "--deadline", "18:55",
                        "--state-dir", str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 0 and "decision" in r.stdout
    assert not list(tmp_path.iterdir())
