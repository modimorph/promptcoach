import contextlib
import datetime as dt
import json
from pathlib import Path

import pytest

import coachlab.evalrun as EV
import coachlab.scorers as SC
import coachlab.train as TR
from coachlab import nightly as N
from coachlab import pc_stages as PS
from coachlab import labels as LB
from coachlab import teacher as TE
from coachlab.harvest import read_jsonl, write_jsonl
from coachlab.ledger import Ledger
from test_gate_ledger import Stub

TZ = dt.timezone(dt.timedelta(hours=3))


def T(h, m=0, day=19):
    return dt.datetime(2026, 11, day, h, m, tzinfo=TZ)


@pytest.fixture
def world(cfg, monkeypatch, tmp_path):
    d = Path(cfg["paths"]["data_dir"])
    rng = __import__("random").Random(5)
    words = ["".join(rng.choices("abcdefghijklmnopqrstuvwxyz", k=12)) for _ in range(400)]
    prompts = [{"pid": f"{i:016x}", "ts": "2026-11-01", "text": f"pls fix bad {words[i]} build number {i}"} for i in range(400)]
    write_jsonl(d / "clean" / "prompts.jsonl", prompts)
    write_jsonl(d / "clean" / "events.jsonl", [])
    cfg["gate"]["bootstrap"] = 300
    cfg["train"]["base_model"] = "stub-base"
    cfg["teacher"]["max_per_period"] = 1000

    def ask_factory(url, model):
        def ask(system, user):
            n = int(user.split()[-1])
            if n % 5 == 0:
                return json.dumps({"rewrite": user, "changed": False})
            return json.dumps({"rewrite": user.replace("pls fix bad", "Please fix the") + ".", "changed": True})
        return ask
    monkeypatch.setattr(TE, "http_ask", ask_factory)
    monkeypatch.setattr(PS, "Writer", lambda ctx: contextlib.nullcontext())

    quality = {"next": "good"}

    def fake_train(arm, data_dir, out, cfg_, deadline, addresses=None, period="", init_adapter=None, **kw):
        rows = sum(1 for _ in open(Path(data_dir) / f"{arm}.jsonl"))
        out.mkdir(parents=True, exist_ok=True)
        return {"id": f"lora-{period}-{arm}-{quality['next'][:6]:0<6}", "adapter": str(out), "rows": rows, "steps_done": 10,
                "train_loss": 1.0, "stopped_by_deadline": False, "quality": quality["next"]}
    monkeypatch.setattr(TR, "train", fake_train)

    def fake_eval(base, champ, chall, golden, heldout, out, **kw):
        good = quality["next"] == "good"
        res = {"golden": [{**g, "champ_out": g["input"] if champ is None else g["ref"],
                           "chall_out": (g["ref"] if good else g["input"] + " bad")} for g in golden], "heldout": []}
        Path(out).write_text(json.dumps(res))
        return {"golden": len(golden), "heldout": 0}
    monkeypatch.setattr(EV, "run", fake_eval)
    monkeypatch.setattr(SC, "RealScorers", lambda *a, **k: Stub())
    stub = Stub()
    monkeypatch.setattr(SC, "judge_panel", lambda c: {"writer": {"family": "qwen", "fn": stub.judge}})
    return cfg, quality


def owner_labels(cfg, period, prefer="y", tmp=None):
    sheet = Path(cfg["paths"]["data_dir"]) / "labels" / period
    key = {r["item"]: r["a"] for r in read_jsonl(sheet / "key.jsonl")}
    exp = sheet.parent / f"{period}-labels.json"
    exp.write_text(json.dumps({"sheet": period, "labels": {i: ("A" if a == prefer else "B") for i, a in key.items()}}))
    return LB.import_export(exp, sheet)


def run_period(cfg, when, period):
    return N.run(cfg, PS.STAGES, now=when, period=period, now_fn=lambda: when, log=lambda s: None, guard_wait=lambda c: (True, "stub"))


def test_bootstrap_promotes_then_worse_rejected_and_reminded(world):
    cfg, quality = world
    st = run_period(cfg, T(20, 5), "p00000-a")
    assert st["finished"], st
    assert st["done"]["teacher"]["asked"] == 400 and st["done"]["choose_arm"]["arm"] == "sft"
    assert isinstance(st["done"]["datasets"]["golden_frozen"], dict)
    L = Ledger(cfg["paths"]["state_dir"])
    assert st["done"]["decide"]["decision"] == "reject" and st["done"]["judge"]["failing"] == ["quality"]
    assert st["done"]["judge"]["quality"]["source"] == "none" and L.champion()["id"] == "base"
    sheet = Path(st["done"]["judge"]["sheet"])
    assert sheet.exists() and sheet.name == "sheet.html"
    rep = Path(st["done"]["report"]["report"]).read_text()
    assert "Label sheet" in rep and "pls fix bad" not in rep
    got = owner_labels(cfg, "p00000-a")
    assert got["labels"] >= 20

    quality["next"] = "worse"
    cfg["train"]["min_rows"] = {"sft": 50, "kto": 999, "dpo": 999}
    st2 = run_period(cfg, T(20, 5, day=20), "p00001-b")
    rg = st2["done"]["regate"]["regated"]
    assert rg and rg[0]["period"] == "p00000-a" and rg[0]["decision"] == "promote"
    assert L.champion()["id"].startswith("lora-p00000-a-sft")
    assert st2["done"]["decide"]["decision"] == "reject"
    assert st2["done"]["judge"]["quality"]["source"] == "veto"
    assert L.champion()["id"].startswith("lora-p00000-a")
    rem = L.open_reminders()
    assert len(rem) == 1 and "quality" in rem[0]["failing"] and rem[0]["period"] == "p00001-b"

    quality["next"] = "good"
    st3 = run_period(cfg, T(20, 5, day=21), "p00002-c")
    rep = Path(st3["done"]["report"]["report"]).read_text()
    assert st3["open_reminders"] == [rem[0]["id"]]
    assert rep.index(rem[0]["id"]) < rep.index("## Result")
    assert st3["done"]["choose_arm"]["addresses"] == [rem[0]["id"]]
    assert st3["done"]["decide"]["decision"] == "reject"
    for p in ("p00000-a", "p00001-b", "p00002-c"):
        assert "pls fix bad" not in Path(cfg["paths"]["state_dir"], "reports", f"{p}.md").read_text()


def test_crash_in_judge_resumes_without_retraining(world, monkeypatch):
    cfg, quality = world
    calls = {"train": 0, "judge": 0}
    real_train, real_judge = TR.train, PS.judge

    def counting_train(*a, **k):
        calls["train"] += 1
        return real_train(*a, **k)

    def flaky_judge(ctx):
        calls["judge"] += 1
        if calls["judge"] == 1:
            raise RuntimeError("writer hung")
        return real_judge(ctx)
    monkeypatch.setattr(TR, "train", counting_train)
    stages = [N.Stage(s.name, flaky_judge if s.name == "judge" else s.fn, s.gpu, s.always) for s in PS.STAGES]
    with pytest.raises(RuntimeError):
        N.run(cfg, stages, now=T(20, 5), period="p9", now_fn=lambda: T(20, 5), log=lambda s: None, guard_wait=lambda c: (True, ""))
    st = N.run(cfg, stages, now=T(20, 30), period="p9", now_fn=lambda: T(20, 30), log=lambda s: None, guard_wait=lambda c: (True, ""))
    assert st["finished"] and calls == {"train": 1, "judge": 2} and st["attempts"] == 2


def test_failure_after_last_attempt_becomes_reminder(cfg):
    sd = Path(cfg["paths"]["state_dir"]) / "runs" / "pE"
    sd.mkdir(parents=True)
    (sd / "state.json").write_text(json.dumps({"attempts": 3, "errors": [{"stage": "train", "error": "OOM"}]}))
    N.record_failure(cfg, "pE", RuntimeError("OOM"), 3)
    rem = Ledger(cfg["paths"]["state_dir"]).open_reminders()
    assert rem[0]["id"] == "pE-error" and rem[0]["failing"] == ["train"]


def test_choose_arm_logic(cfg):
    c = {"sft": 100, "kto": 50, "dpo": 5}
    assert PS.choose_arm_logic(cfg, c, {"id": "base"}, 7) == "sft"
    assert PS.choose_arm_logic(cfg, {"sft": 10}, {"id": "base"}, 0) is None
    champ = {"id": "lora-x"}
    assert PS.choose_arm_logic(cfg, c, champ, 0) == "sft"
    assert PS.choose_arm_logic(cfg, c, champ, 1) == "kto"
    assert PS.choose_arm_logic(cfg, c, champ, 2) == "sft"


def test_no_base_model_stops_after_teacher_and_still_reports(world):
    cfg, _ = world
    cfg["train"]["base_model"] = ""
    st = run_period(cfg, T(20, 5), "pB")
    assert st["done"]["teacher"]["asked"] == 400 and "base_model" in st["stopped"] and "train" not in st["done"]
    assert "report" in st["done"] and not st.get("finished")


def test_rerun_after_early_stop_does_not_train(world):
    cfg, _ = world
    cfg["train"]["base_model"] = ""
    run_period(cfg, T(20, 5), "pR")
    cfg["train"]["base_model"] = "stub-base"
    st = run_period(cfg, T(20, 35), "pR")
    assert "train" not in st["done"] and st["attempts"] == 2 and not st.get("finished")
