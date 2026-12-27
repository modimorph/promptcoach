import datetime as dt
import json
import types
from pathlib import Path

import pytest

from coachlab import datasets as D
from coachlab import evalrun as EV
from coachlab import nightly as N
from coachlab import pc_stages as PS
from coachlab import scorers as SC
from coachlab.deadline import DeadlineExceeded, make_check
from coachlab.harvest import harvest_transcripts, write_jsonl
from coachlab.ledger import Ledger
from test_pc_stages_e2e import world, run_period, T  # noqa: F401  (fixture + helpers)
from test_review_fixes import _ctx

TZ = dt.timezone(dt.timedelta(hours=3))


def _dctx(cfg, tmp_path, now, deadline):
    d = Path(cfg["paths"]["data_dir"])
    D.freeze_golden([{"gid": "g1", "kind": "keep", "input": "fix the build please", "ref": "Please fix the build."}], d / "golden" / "golden.jsonl")
    write_jsonl(d / "datasets" / "p1" / "heldout.jsonl", [])
    rd = tmp_path / "state" / "runs" / "p1"
    rd.mkdir(parents=True)
    cfg["train"]["base_model"] = "stub"
    return types.SimpleNamespace(cfg=cfg, period="p1", run_dir=rd, ledger=Ledger(tmp_path / "state"), now=lambda: now, deadline=deadline,
                                 state={"done": {"train": {"adapter": "/a"}, "choose_arm": {"arm": "sft"}}}, log=lambda s: None)


def test_make_check_raises_only_after_deadline():
    ctx = types.SimpleNamespace(deadline=T(23, 50), now=lambda: T(23, 49) + dt.timedelta(seconds=59))
    make_check(ctx)()
    ctx.now = lambda: T(23, 50)
    with pytest.raises(DeadlineExceeded):
        make_check(ctx)()


def test_evalrun_stops_between_batches_and_writes_nothing(tmp_path, monkeypatch):
    calls = {"n": 0}

    class FakeGen:
        def __init__(self, base, adapters): pass
        def generate(self, who, inputs, system, check=None, **kw):
            calls["n"] += 1
            check()
            return ["x"] * len(inputs)
    monkeypatch.setattr(EV, "Gen", FakeGen)

    def check():
        if calls["n"] >= 1:
            raise DeadlineExceeded("late")
    out = tmp_path / "o.json"
    with pytest.raises(DeadlineExceeded):
        EV.run("b", None, "/a", [{"input": "i"}], [], out, check=check)
    assert not out.exists()


def test_eval_gen_timeout_rejects_safely(cfg, tmp_path, monkeypatch):
    ctx = _dctx(cfg, tmp_path, T(23, 51), T(23, 50))

    def late(*a, **k):
        raise DeadlineExceeded("window deadline reached")
    monkeypatch.setattr(EV, "run", late)
    out = PS.eval_gen(ctx)
    assert out["stop_period"] and out["decision"] == "reject"
    rem = ctx.ledger.open_reminders()
    assert [e["failing"] for e in rem] == [["eval_gen"]] and ctx.ledger.champion()["id"] == "base"


def test_judge_past_deadline_rejects_safely_and_writes_no_gate(cfg, tmp_path, monkeypatch):
    ctx = _dctx(cfg, tmp_path, T(23, 51), T(23, 50))
    gold = [{"gid": "g1", "kind": "keep", "input": "fix the build please", "ref": "Please fix the build.",
             "champ_out": "Fix the build.", "chall_out": "Please fix the build."}]
    (ctx.run_dir / "eval_outputs.json").write_text(json.dumps({"golden": gold, "heldout": []}))

    class Stub:
        def __init__(self, *a, **k): pass
        def meaning(self, a, b): return {"emb": 1.0, "nli_fwd": 1.0, "nli_bwd": 1.0}
        def judge(self, *a): return "tie"
    monkeypatch.setattr(SC, "RealScorers", Stub)
    monkeypatch.setattr(PS, "Writer", lambda c: __import__("contextlib").nullcontext())
    out = PS.judge(ctx)
    assert out["stop_period"] and out["decision"] == "reject"
    assert not (ctx.run_dir / "gate.json").exists()
    assert ctx.ledger.open_reminders()[0]["failing"] == ["judge"]


def test_nightly_stops_at_timeout_runs_report_not_decide(world, monkeypatch):
    cfg, quality = world

    def late(*a, **k):
        raise DeadlineExceeded("window deadline reached")
    monkeypatch.setattr(EV, "run", late)
    st = run_period(cfg, T(20, 5), "p00000-a")
    assert not st.get("finished") and "eval_gen" in st["stopped"]
    assert "decide" not in st["done"] and "report" in st["done"] and "eval_gen" in st["done"]
    assert Ledger(cfg["paths"]["state_dir"]).champion()["id"] == "base"


def test_failed_hook_reopens_the_reminders_the_promotion_closed(tmp_path):
    ctx = _ctx(tmp_path, hook="exit 3")
    L = ctx.ledger
    L.append({"type": "decision", "id": "p0-sft-x", "period": "p0", "arm": "sft", "decision": "reject", "failing": ["quality"], "gates": {}, "addresses": []})
    ctx.state["done"]["choose_arm"]["addresses"] = ["p0-sft-x"]
    PS.decide(ctx)
    ids = {e["id"] for e in L.open_reminders()}
    assert "p0-sft-x" in ids and any(i.endswith("-hook") for i in ids)
    assert L.champion()["id"] == "base"
    PS.decide(ctx)
    assert L.champion()["id"] == "base" and "p0-sft-x" in {e["id"] for e in L.open_reminders()}


def test_successful_promotion_keeps_reminder_closed(tmp_path):
    ctx = _ctx(tmp_path, hook="exit 0")
    ctx.ledger.append({"type": "decision", "id": "p0-sft-x", "period": "p0", "arm": "sft", "decision": "reject", "failing": ["quality"], "gates": {}, "addresses": []})
    ctx.state["done"]["choose_arm"]["addresses"] = ["p0-sft-x"]
    PS.decide(ctx)
    assert ctx.ledger.open_reminders() == [] and ctx.ledger.champion()["id"].startswith("lora")


def test_golden_lock_records_teacher_version(tmp_path):
    dev = [{"pid": f"g{i}", "text": f"t{i}"} for i in range(6)]
    teacher = {f"g{i}": {"ok": True, "rewrite": f"T{i}.", "changed": True, "teacher_version": "teacher-v1"} for i in range(6)}
    rows = D.propose_golden(dev, teacher, n_rewrite=4, n_keep=0)
    info = D.freeze_golden(rows, tmp_path / "golden.jsonl")
    assert info["teacher_version"] == "teacher-v1"
    assert json.loads((tmp_path / "golden.lock").read_text())["teacher_version"] == "teacher-v1"


def test_golden_refuses_to_mix_teacher_versions(tmp_path):
    dev = [{"pid": f"g{i}", "text": f"t{i}"} for i in range(6)]
    teacher = {f"g{i}": {"ok": True, "rewrite": f"T{i}.", "changed": True, "teacher_version": f"teacher-v{i % 2}"} for i in range(6)}
    with pytest.raises(ValueError, match="several teacher versions"):
        D.propose_golden(dev, teacher, n_rewrite=6, n_keep=0)
    rows = [{"gid": "a", "kind": "keep", "input": "i", "ref": "r", "teacher_version": "v0"},
            {"gid": "b", "kind": "keep", "input": "j", "ref": "s", "teacher_version": "v1"}]
    with pytest.raises(ValueError):
        D.freeze_golden(rows, tmp_path / "g.jsonl")
    assert not (tmp_path / "g.jsonl").exists()


def test_datasets_stage_ignores_cache_rows_of_other_teacher_versions(world):
    cfg, _ = world
    cfg["teacher"]["version"] = "teacher-v0"
    d = Path(cfg["paths"]["data_dir"])
    st = run_period(cfg, T(20, 5), "p00000-a")
    lock = json.loads((d / "golden" / "golden.lock").read_text())
    from coachlab import teacher as TE
    tv = TE.cache_version("teacher-v0")
    assert lock["teacher_version"] == tv
    assert {r["teacher_version"] for r in D.load_golden(d / "golden" / "golden.jsonl")} == {tv}


def test_harvest_bounds_compare_instants_not_strings(tmp_path):
    f = tmp_path / "s.jsonl"
    stamps = ["2026-11-12T10:30:00+03:00", "2026-11-12T08:30:00.500Z", "not a time"]
    rows = [{"type": "user", "uuid": f"u{i}", "timestamp": s, "cwd": "/w", "entrypoint": "cli", "sessionId": "s",
             "origin": {"kind": "human"}, "message": {"role": "user", "content": f"please check the build number {i}"}} for i, s in enumerate(stamps)]
    f.write_text("\n".join(json.dumps(r) for r in rows))
    base = {"origins": ["human"], "entrypoints": ["cli"], "exclude_cwd": []}
    kept = harvest_transcripts(str(f), {**base, "max_ts": "2026-11-12T08:00:00Z"})[0]
    assert [r["uid"] for r in kept] == ["u0"]
    kept = harvest_transcripts(str(f), {**base, "min_ts": "2026-11-12T08:00:00Z"})[0]
    assert [r["uid"] for r in kept] == ["u1"]
    with pytest.raises(ValueError):
        harvest_transcripts(str(f), {**base, "max_ts": "2026-11-12T08:00:00"})


def test_sim_names_its_period_with_run_period():
    src = (Path(__file__).resolve().parent.parent / "sim" / "simulate.py").read_text()
    assert "N.run_period(cfg, clock.now())" in src and "N.period_id(" not in src
