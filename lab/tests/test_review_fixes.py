import dataclasses
import datetime as dt
import json
import random
import string
import types
from pathlib import Path

import pytest

from coachlab import clean
from coachlab import datasets as D
from coachlab import nightly as N
from coachlab import pc_stages as PS
from coachlab import train as TR
from coachlab.harvest import read_jsonl, write_jsonl
from coachlab.ledger import Ledger
from test_harvest_clean import ev

TZ = dt.timezone(dt.timedelta(hours=3))


def T(h, m=0, s=0, day=19):
    return dt.datetime(2026, 11, day, h, m, s, tzinfo=TZ)


def fake(prefix, n, seed=1):
    return prefix + "".join(random.Random(seed).choices(string.ascii_letters + string.digits, k=n))


def _world(cfg, prompts, events, golden=None):
    d = Path(cfg["paths"]["data_dir"])
    write_jsonl(d / "clean" / "prompts.jsonl", prompts)
    write_jsonl(d / "clean" / "events.jsonl", events)
    write_jsonl(d / "teacher" / "cache.jsonl", [{"pid": p["pid"], "teacher_version": "teacher-v0", "ok": True,
                                                  "rewrite": p["text"].capitalize() + ".", "changed": True} for p in prompts])
    if golden:
        D.freeze_golden(golden, d / "golden" / "golden.jsonl")
    return d


def _texts(rows):
    out = []
    for r in rows:
        for k in ("prompt", "completion", "chosen", "rejected"):
            v = r.get(k)
            if isinstance(v, list):
                out += [m["content"] for m in v]
    return out


def test_events_matching_golden_or_dev_text_never_train(cfg):
    gtxt = "please check why the nightly build of the coach fails on the pc"
    golden = [{"gid": "g1", "kind": "keep", "input": gtxt, "ref": gtxt}]
    prompts = [{"pid": f"{i:016x}", "ts": "2026-11-01", "text": f"rename the folder number {i} and push it"} for i in range(30)]
    dev = next(p for p in prompts if D.is_dev(p["pid"], 0.1))
    evs = [ev(1, "deny", original=gtxt, final_text=gtxt, ts="2026-11-10T20:00:00+03:00"),
           ev(2, "deny", original=gtxt + " now", final_text=gtxt + " now", ts="2026-11-10T20:00:00+03:00"),
           ev(3, "edit", original=dev["text"], ts="2026-11-10T20:00:00+03:00"),
           ev(4, "approve", ts="2026-11-10T20:00:00+03:00")]
    d = _world(cfg, prompts, evs, golden)
    n = D.build(cfg, "pX", now=T(21))
    out = d / "datasets" / "pX"
    texts = _texts(read_jsonl(out / "kto.jsonl") + read_jsonl(out / "dpo.jsonl") + read_jsonl(out / "sft.jsonl"))
    assert not any(gtxt in t for t in texts), "golden input leaked into training rows"
    assert dev["text"] not in texts, "dev prompt leaked into training rows"
    assert n["kto"] == 1 and n["events_dropped_leak"] == 3


def test_train_prompt_near_duplicate_of_frozen_golden_is_dropped(cfg):
    gtxt = "please look at the failing test in the lab folder and fix it"
    golden = [{"gid": "old", "kind": "rewrite", "input": gtxt, "ref": "Please fix it."}]
    prompts = [{"pid": f"{i:016x}", "ts": "2026-11-01", "text": f"rename the folder number {i} and push it"} for i in range(30)]
    near = {"pid": "f" * 16, "ts": "2026-11-20", "text": gtxt + "!"}
    assert not D.is_dev(near["pid"], 0.1)
    d = _world(cfg, prompts + [near], [], golden)
    n = D.build(cfg, "pY", now=T(21))
    assert not any(gtxt in t for t in _texts(read_jsonl(d / "datasets" / "pY" / "sft.jsonl")))
    assert n["train_prompts_dropped_leak"] == 1


def test_train_events_sharing_text_with_heldout_are_dropped(cfg):
    old = ev(1, "deny", ts="2026-11-10T20:00:00+03:00")
    new = ev(2, "deny", original=old["original"], final_text=old["original"], rewrite=old["rewrite"], ts="2026-11-19T10:00:00+03:00")
    other = ev(3, "approve", ts="2026-11-10T20:00:00+03:00")
    d = _world(cfg, [], [old, new, other])
    n = D.build(cfg, "pZ", now=T(21))
    kto = read_jsonl(d / "datasets" / "pZ" / "kto.jsonl")
    assert n["heldout"] == 1 and n["kto"] == 1
    assert all(r["prompt"][1]["content"] != old["original"] for r in kto)


def test_env_style_secret_names_are_redacted():
    s = [fake("", 32), "hunter2hunter2xx", fake("", 40, 5).replace("a", "/"), fake("", 30, 7), fake("sk_live_", 28, 9), fake("", 20, 11)]
    cases = [(f"export OPENAI_API_KEY={s[0]}", s[0]), (f"DB_PASSWORD={s[1]}", s[1]), (f"AWS_SECRET_ACCESS_KEY={s[2]}", s[2]),
             (f'GITHUB_TOKEN="{s[3]}"', s[3]), (f"stripe key {s[4]} please", s[4]), (f"MY_APP_SECRET: {s[5]}", s[5])]
    for c, secret in cases:
        t, hits = clean.redact_regex(c)
        assert secret not in t, (c, t)
        assert hits
    for safe in ("set max_tokens = 512 in the config", "tokenizer = AutoTokenizer.from_pretrained(base)",
                 "the TOKEN_LIMIT=4096 is too low", "please rename secret_santa.py to gifts.py"):
        assert clean.redact_regex(safe)[0] == safe, safe


def test_event_extra_text_fields_are_redacted():
    sk = fake("sk-ant-", 40, 13)
    e = ev(1, "approve", post_edit=f"Please fix build 1 with key {sk}.")
    out, st = clean.clean_events([e], None)
    assert sk not in json.dumps(out)


def _ctx(tmp_path, hook=""):
    state = tmp_path / "state"
    rd = state / "runs" / "p1"
    rd.mkdir(parents=True)
    (rd / "gate.json").write_text(json.dumps({"decision": "promote", "failing": [], "gates": {}}))
    cfg = {"train": {"base_model": "base"}, "serve": {"promote_hook": hook}}
    st = {"done": {"train": {"id": "lora-p1-sft-abc123", "adapter": "/a/p1"}, "choose_arm": {"arm": "sft", "addresses": []}}}
    return types.SimpleNamespace(cfg=cfg, period="p1", run_dir=rd, ledger=Ledger(state), state=st, log=lambda s: None)


def test_crash_between_ledger_line_and_champion_write_is_completed_on_resume(tmp_path, monkeypatch):
    ctx = _ctx(tmp_path)
    real = Ledger.set_champion
    calls = {"n": 0}

    def flaky(self, new):
        calls["n"] += 1
        if calls["n"] == 1:
            raise OSError("power cut")
        return real(self, new)
    monkeypatch.setattr(Ledger, "set_champion", flaky)
    with pytest.raises(OSError):
        PS.decide(ctx)
    PS.decide(ctx)
    assert ctx.ledger.champion()["id"] == "lora-p1-sft-abc123"
    assert [e["id"] for e in ctx.ledger.champion()["history"]] == ["base"]


def test_failed_promote_hook_rolls_back_champion_and_reminds(tmp_path):
    ctx = _ctx(tmp_path, hook="exit 3")
    out = PS.decide(ctx)
    assert out["hook_rc"] == 3
    assert ctx.ledger.champion()["id"] == "base"
    assert any("promote_hook" in e["failing"] for e in ctx.ledger.open_reminders())


def test_set_champion_twice_does_not_put_itself_in_history(tmp_path):
    L = Ledger(tmp_path)
    L.set_champion({"id": "a", "adapter": "/a"})
    L.set_champion({"id": "a", "adapter": "/a"})
    assert [h["id"] for h in L.champion()["history"]] == ["base"]


def test_task_start_two_seconds_early_names_tonights_period(cfg):
    tonight = N.period_id(cfg, T(20, 0, 5, day=20))
    assert N.run_period(cfg, T(19, 59, 58, day=20)) == tonight
    assert N.run_period(cfg, T(23, 0, day=20)) == tonight
    assert N.run_period(cfg, T(12, 0, day=20)) == N.period_id(cfg, T(12, 0, day=20))
    st = N.run(cfg, [], now=T(19, 59, 58, day=20), now_fn=lambda: T(19, 59, 58, day=20), log=lambda s: None)
    assert st["period"] == tonight


def test_pick_strict_raises_when_a_critical_kwarg_is_dropped():
    @dataclasses.dataclass
    class Cfg:
        learning_rate: float = 0.0
        max_seq_length: int = 0

    with pytest.raises(ValueError, match="beta"):
        TR.pick_strict(Cfg, ["beta", "max_length"], learning_rate=1e-5, beta=0.1, max_length=512)
    assert TR.pick_strict(Cfg, ["max_length"], learning_rate=1e-5, max_length=512) == {"learning_rate": 1e-5, "max_seq_length": 512}


def test_reference_check_flags_reference_that_is_not_the_starting_policy():
    assert TR.ref_check({"rewards/chosen": 0.0003, "rewards/rejected": -0.0001}) is None
    assert TR.ref_check({"loss": 0.69}) is None
    assert "reference" in TR.ref_check({"rewards/chosen": 0.9, "rewards/rejected": 0.7})


def test_kto_rows_are_shuffled_before_the_sequential_sampler():
    rows = [{"prompt": f"p{i // 2}", "completion": f"c{i}", "label": bool(i % 2)} for i in range(40)]
    a, b = TR.shuffled(rows, 7), TR.shuffled(rows, 7)
    assert a == b and a != rows and sorted(map(json.dumps, a)) == sorted(map(json.dumps, rows))


def test_loading_guard_rejects_missing_weights():
    TR.check_loading({"missing_keys": [], "unexpected_keys": ["model.visual.blocks.0.attn.qkv.weight"]})
    with pytest.raises(RuntimeError, match="missing"):
        TR.check_loading({"missing_keys": ["model.layers.0.mlp.up_proj.weight"], "unexpected_keys": []})


def test_rl_arms_use_their_own_learning_rate(cfg):
    assert TR.arm_lr(cfg["train"], "sft") == cfg["train"]["lr"]
    assert TR.arm_lr(cfg["train"], "kto") <= 1e-5 and TR.arm_lr(cfg["train"], "dpo") <= 1e-5


def test_base_model_change_stops_instead_of_loading_a_foreign_adapter(tmp_path):
    state = tmp_path / "state"
    L = Ledger(state)
    L.set_champion({"id": "lora-a", "adapter": "/a", "base_model": "qwen3.5-4b"})
    (tmp_path / "data" / "golden").mkdir(parents=True)
    (tmp_path / "data" / "golden" / "golden.lock").write_text("{}")
    ctx = types.SimpleNamespace(cfg={"train": {"base_model": "qwen3.5-2b", "arm_rotation": ["sft"], "min_rows": {"sft": 1}},
                                     "paths": {"data_dir": str(tmp_path / "data")}},
                                period="p00003-x", ledger=L, state={"done": {"datasets": {"sft": 99}}})
    out = PS.choose_arm(ctx)
    assert out.get("stop_period") and "base" in out["why"]
