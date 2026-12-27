import datetime as dt
import json

import pytest

from coachlab import datasets as D
from coachlab import teacher as TE
from coachlab.harvest import read_jsonl, write_jsonl
from test_harvest_clean import ev

SYS = "SYS"


def test_arm_rows_match_schema_table():
    evs = [ev(1, "approve"), ev(2, "deny"), ev(3, "edit"), ev(4, "timeout")]
    sft = D.sft_rows([], {}, evs, SYS, 0.15)
    assert [r["src"] for r in sft] == ["approve", "edit", "edit"]
    assert sft[1]["completion"][0]["content"] == "Fix build 3 now."
    assert sft[0]["prompt"] == [{"role": "system", "content": SYS}, {"role": "user", "content": "pls fix build 1"}]
    kto = D.kto_rows(evs, SYS)
    assert [r["label"] for r in kto] == [True, False, False, True]
    dpo = D.dpo_rows(evs, SYS)
    assert len(dpo) == 2 and dpo[0]["chosen"][0]["content"] == "pls fix build 2" and dpo[1]["chosen"][0]["content"] == "Fix build 3 now."
    assert len(D.dpo_rows(evs, SYS, deny_as_identity_pair=False)) == 1
    ho = D.heldout_rows(evs)
    assert [h["label"] for h in ho] == [1, 0, 0]


def test_teacher_identity_cap():
    prompts = [{"pid": f"p{i}", "text": f"text {i}"} for i in range(20)]
    teacher = {f"p{i}": {"ok": True, "rewrite": f"Text {i}.", "changed": i < 10} for i in range(20)}
    rows = D.sft_rows(prompts, teacher, [], SYS, 0.15)
    assert len(rows) == 10 + 3


def test_time_split():
    now = dt.datetime(2026, 11, 19, 21, 0, tzinfo=dt.timezone(dt.timedelta(hours=3)))
    evs = [ev(1, ts="2026-11-10T20:00:00+03:00"), ev(2, ts="2026-11-18T20:00:00+03:00")]
    tr, ho = D.split_events(evs, now, 3)
    assert [e["id"] for e in tr] == ["evt000001"] and [e["id"] for e in ho] == ["evt000002"]


def test_golden_freeze_is_write_once_and_tamper_evident(tmp_path):
    dev = [{"pid": f"g{i}", "text": f"t{i}"} for i in range(10)]
    teacher = {f"g{i}": {"ok": True, "rewrite": f"T{i}.", "changed": i % 2 == 0} for i in range(10)}
    rows = D.propose_golden(dev, teacher, n_rewrite=3, n_keep=2)
    assert sum(r["kind"] == "rewrite" for r in rows) == 3 and sum(r["kind"] == "keep" for r in rows) == 2
    p = tmp_path / "golden.jsonl"
    info = D.freeze_golden(rows, p)
    assert info["n"] == 5 and D.load_golden(p) == rows
    with pytest.raises(FileExistsError):
        D.freeze_golden(rows, p)
    p.write_text(p.read_text().replace("T0.", "X0."))
    with pytest.raises(ValueError):
        D.load_golden(p)


def test_build_end_to_end(cfg):
    d = D.C.P(cfg["paths"]["data_dir"])
    prompts = [{"pid": f"{i:016x}", "ts": "2026-11-01", "text": f"please fix thing {i}"} for i in range(40)]
    write_jsonl(d / "clean" / "prompts.jsonl", prompts)
    write_jsonl(d / "clean" / "events.jsonl", [ev(i, "approve" if i % 2 else "deny", ts="2026-11-10T20:00:00+03:00") for i in range(10)])
    write_jsonl(d / "teacher" / "cache.jsonl", [{"pid": p["pid"], "teacher_version": TE.cache_version("teacher-v0"), "ok": True, "rewrite": p["text"].capitalize() + ".", "changed": True} for p in prompts[:30]])
    n = D.build(cfg, "p00001-test", now=dt.datetime(2026, 11, 19, 21, tzinfo=dt.timezone.utc))
    assert n["kto"] == 10 and n["dpo"] == 5 and n["heldout"] == 0 and n["teacher_todo"] == 10
    assert n["sft"] == 5 + sum(1 for p in prompts[:30] if not D.is_dev(p["pid"], 0.1))
    man = json.loads((d / "datasets" / "p00001-test" / "manifest.json").read_text())
    assert man["counts"]["kto"] == 10
    todo = read_jsonl(d / "datasets" / "p00001-test" / "teacher_todo.jsonl")
    devs = [D.is_dev(p["pid"], 0.1) for p in todo]
    assert devs == sorted(devs, reverse=True)


def test_teacher_check_reasons():
    assert TE.check("pls fix the build", "Please fix the build.", 0.5) is None
    assert TE.check("pls fix the build", "Sure! Here is the fixed build script: ...", 0.5) == "preamble"
    assert TE.check("fix it", "fix it " + "and much more " * 20, 0.5) == "length"
    assert TE.check("run `make test` in ~/cluster/prompt-coach now", "Run the tests in the project folder now.", 0.9) == "protected_span"
    assert TE.check("the cat sat on the mat today", "a dog ran in a park yesterday", 0.5) == "edit_ratio"


def test_teacher_run_resume_and_errors(tmp_path):
    prompts = [{"pid": f"p{i}", "text": f"pls fix build number {i}"} for i in range(5)]
    calls = []

    def ask(system, user):
        calls.append(user)
        if user.endswith("3"):
            return "not json"
        if user.endswith("4"):
            return '{"rewrite": "pls fix build number 4", "changed": false}'
        return json.dumps({"rewrite": user.replace("pls", "Please"), "changed": True})

    cache = tmp_path / "cache.jsonl"
    st = TE.run(prompts[:4], cache, ask, "v0", 10, 0.5)
    assert st == {"asked": 4, "ok": 3, "rejected": {}, "errors": 1, "skipped_cached": 0}
    st2 = TE.run(prompts, cache, ask, "v0", 10, 0.5)
    assert st2["skipped_cached"] == 4 and st2["asked"] == 1
    rows = {r["pid"]: r for r in read_jsonl(cache)}
    assert rows["p4"]["changed"] is False and rows["p4"]["ok"] and not rows["p3"]["ok"]
    assert TE.run(prompts, cache, ask, "v1", 2, 0.5)["asked"] == 2


def test_teacher_cache_misses_when_prompt_text_changes(tmp_path, monkeypatch):
    cache = tmp_path / "c.jsonl"
    prompts = [{"pid": "a", "text": "hello there"}]
    ask = lambda s, u: '{"rewrite": "Hello there.", "changed": true}'
    assert TE.run(prompts, cache, ask, "v0", 5, 0.5)["asked"] == 1
    assert TE.run(prompts, cache, ask, "v0", 5, 0.5)["skipped_cached"] == 1
    monkeypatch.setattr(TE, "system_prompt", lambda name="teacher_json": "different prompt text")
    assert TE.run(prompts, cache, ask, "v0", 5, 0.5)["asked"] == 1
