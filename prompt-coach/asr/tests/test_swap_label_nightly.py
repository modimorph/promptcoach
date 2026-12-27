import json
import os
from pathlib import Path

import pytest

from asrlab import label as L, nightly as N, swap as W
from conftest import wjsonl


def mkmodel(d: Path) -> Path:
    d.mkdir(parents=True); (d / "model.safetensors").write_bytes(b"x"); (d / "config.json").write_text("{}")
    return d


def test_swap_ok_and_auto_rollback(tmp_path, monkeypatch):
    monkeypatch.setattr(W, "LOG", tmp_path / "swap.log")
    m = tmp_path / "models"
    a, b, c = mkmodel(m / "base"), mkmodel(m / "b"), mkmodel(m / "c")
    W.flip(m / "current", a)
    kicks = []
    ok = W.swap(b, m, expect=[{"audio": "x", "expect": "hi"}], idle=lambda: True, kick=lambda: kicks.append(1),
                ready=lambda **k: 0.1, smoke_fn=lambda e, model: {"pass": True, "n": 1})
    assert ok["swapped"] and (m / "current").resolve() == b.resolve() and (m / "previous").resolve() == a.resolve()
    assert not c.exists()
    bad = W.swap(mkmodel(m / "d"), m, expect=[{"audio": "x", "expect": "hi"}], idle=lambda: True,
                 kick=lambda: kicks.append(1), ready=lambda **k: 0.1, smoke_fn=lambda e, model: {"pass": False, "n": 1})
    assert bad["rolled_back"] and (m / "current").resolve() == b.resolve()
    assert len(kicks) == 3
    e = mkmodel(m / "e")
    ok2 = W.swap(e, m, idle=lambda: True, kick=lambda: kicks.append(1), ready=lambda **k: 0.1)
    assert ok2["previous"] == "base" and (m / "previous").resolve() == a.resolve()
    assert not b.exists() and not (m / "d").exists()
    busy = W.swap(e, m, idle=lambda: False, kick=lambda: 1 / 0, ready=None)
    assert busy == {"swapped": False, "why": "Hammerspoon busy; retry later"}


def test_apply_init_lua(tmp_path):
    p = tmp_path / "init.lua"
    p.write_text('local STT_URL = "x"\nlocal STT_MODEL  = "mlx-community/Qwen3-ASR-1.7B-8bit"\nlocal WAV = 1\n')
    old = W.apply_init_lua(Path("/m/current"), path=p)
    assert old == "mlx-community/Qwen3-ASR-1.7B-8bit"
    assert 'local STT_MODEL  = "/m/current"' in p.read_text() and (tmp_path / "init.lua.pre-asr-swap.bak").exists()
    assert W.apply_init_lua(Path("/m/current"), path=p) == "/m/current"


def test_label_sheet_and_run(root):
    spans = [{"span_id": f"s{i}", "align": "candidate", "rule_a_core": "asr_error" if i < 10 else "style",
              "heard": "a", "meant": "b", "left": "", "right": "", "audio_ref": "audio/x.opus"} for i in range(80)]
    wjsonl(root / "data/asr/spans/latest.jsonl", spans + [{"span_id": "z", "align": "style"}])
    sheet = L.make_sheet(root, n=40)
    assert len(sheet) == 40 and sum(1 for s in sheet if s["rule_a_core"] == "asr_error") == 10
    keys = iter(["e", "s", "?", "zz", "n", "q"])
    res = L.run(root, ask=lambda _: next(keys), play=False)
    labs = [json.loads(l)["label"] for l in (root / "data/asr/span-labels.jsonl").read_text().splitlines()]
    assert res["labelled"] == 4 and labs == ["E", "S", "?", "N"]


def test_nightly_run_and_gate(root, monkeypatch):
    wjsonl(root / "data/clean/prompts.jsonl", [{"text": "use Hammerspoon and Orca now", "ts": "2026-11-20T10:00:00Z"}] * 3)
    wjsonl(root / "data/events.jsonl", [{"id": "e1", "ts": "2026-11-20T10:00:00+03:00", "source": "stt", "decision": "approve",
                                         "stt_raw": "open cloud code", "final_text": "Open Claude Code.",
                                         "stt_audio_ref": "audio/2026-11-20/e1.opus"}])
    assert N.run(root, None, gpu=False) == 0
    rep = json.loads((root / "asr/reports/latest.json").read_text())
    assert rep["vocab"]["size"] >= 1 and rep["splitter"]["candidates"] == 1 and rep["train"].startswith("skip")
    assert rep["splitter"]["signals"] == {"acoustic": False, "vote": False}
    assert N.gate(root, None) == 0
    rep = json.loads((root / "asr/reports/latest.json").read_text())
    assert rep["champion"] == "base" and rep["last_gate"]["decision"].startswith("none")
    assert N.run(root, "00:00", gpu=False) == 4


def test_nightly_lock(root):
    lock = open(root / "asr/.nightly.lock", "a+")
    import fcntl
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    assert N.main(["run", "--root", str(root), "--no-gpu"]) == 3
