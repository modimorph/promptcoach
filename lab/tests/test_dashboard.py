import json
from pathlib import Path

from coachlab import dashboard as D
from coachlab.harvest import harvest_transcripts, write_jsonl
from coachlab.ledger import Ledger


def mk_run(sd, period, done, **extra):
    rd = Path(sd) / "runs" / period
    rd.mkdir(parents=True)
    (rd / "state.json").write_text(json.dumps({"period": period, "done": done, "attempts": 1, **extra}))
    return rd


def test_dashboard_rows_and_champion_tracking(cfg):
    sd, dd = Path(cfg["paths"]["state_dir"]), Path(cfg["paths"]["data_dir"])
    L = Ledger(sd)
    ev = [{"id": f"e{i:07d}", "ts": f"2026-11-19T1{i % 10}:00:00+03:00", "decision": "approve" if i % 2 else "deny", "latency_ms": 300 + i}
          for i in range(10)]
    write_jsonl(dd / "clean" / "events.jsonl", ev)
    rd = mk_run(sd, "p00000-202611192000", {"inputs": {"prompts": 5}, "datasets": {"teacher_ok": 4, "events_train": 1, "events_heldout": 2},
                                          "choose_arm": {"arm": "sft"}, "train": {"rows": 7}, "decide": {"decision": "promote"}}, finished=True)
    (rd / "gate.json").write_text(json.dumps({"failing": [], "gates": {"quality": {"pass": True, "source": "human:approval", "lb95": 0.3}}}))
    L.record("p00000-202611192000", "sft", {"id": "lora-a"}, "promote", {}, [])
    mk_run(sd, "p00001-202611202000", {}, stopped="guard: reserved by oldproj")
    rows = D.collect(cfg, 7)
    assert [r["decision"] for r in rows] == ["promote", "blocked"]
    assert rows[0]["champion"] == "lora-a" and rows[1]["champion"] == "lora-a"
    assert rows[0]["approve"] == 0.5 and rows[0]["gates"][0].startswith("quality PASS [human:approval]")
    assert any("gpuguard block" in n for n in rows[1]["notes"])
    out = D.generate(cfg, Path(cfg["paths"]["data_dir"]) / "d.html", 7, "TEST")
    html = out.read_text()
    assert html.count("<tr><td") == 2 and "TEST" in html


def test_harvest_max_ts(tmp_path):
    f = tmp_path / "s.jsonl"
    rows = [{"type": "user", "uuid": f"u{i}", "timestamp": f"2026-11-1{i}T10:00:00Z", "cwd": "/w", "entrypoint": "cli", "sessionId": "s",
             "origin": {"kind": "human"}, "message": {"role": "user", "content": f"please check the build number {i}"}} for i in range(1, 5)]
    f.write_text("\n".join(json.dumps(r) for r in rows))
    base = {"origins": ["human"], "entrypoints": ["cli"], "exclude_cwd": []}
    assert len(harvest_transcripts(str(f), base)[0]) == 4
    assert len(harvest_transcripts(str(f), {**base, "max_ts": "2026-11-12T23:59:59Z"})[0]) == 2
