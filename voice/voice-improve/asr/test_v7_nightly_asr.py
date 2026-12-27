import json
import os
import sys
from pathlib import Path

import pytest

VI = Path(__file__).resolve().parent.parent
for p in (os.path.expanduser("~/cluster/prompt-coach/asr"), os.path.expanduser("~/cluster/prompt-coach/lab"), str(VI)):
    if p not in sys.path:
        sys.path.insert(0, p)
from asrlab import nightly as N  # noqa: E402


def rows(n, secs, src="live"):
    return [{"utt": f"u{i}", "src": src, "asr": {"text": "this is a short test sentence", "audio_secs": secs}, "day": "2026-11-23"}
            for i in range(n)]


def fake_vi(tmp, aa=None):
    vi = tmp / "vi"
    (vi / "board").mkdir(parents=True)
    os.symlink(VI / "eval", vi / "eval")
    if aa is not None:
        (vi / "board/aa.json").write_text(json.dumps({"asr": aa}))
    return vi


def scores(edits):
    u = [{"id": f"i{k}", "session": f"s{k % 6}", "edits": e, "n_ref": 20} for k, e in enumerate(edits)]
    return {"utts": u, "wer_noreg_earnings22": 0.1, "wer_noreg_voxpopuli": 0.1, "wer_dictation_gold": sum(edits) / (20 * len(edits)),
            "rtf": 0.1}


@pytest.fixture
def env(tmp_path, monkeypatch):
    r = tmp_path / "coach"
    (r / "data").mkdir(parents=True)
    monkeypatch.setattr(N, "dictation_rows", lambda root: [])
    monkeypatch.setattr(N, "voice_manifest", lambda cr, chosen, out: [
        {"key": c["utt"], "audio": str(out / f"{c['utt']}.flac"), "text": c["text"], "secs": c["secs"]} for c in chosen])
    monkeypatch.setattr(N, "gate_items", lambda vi, root: [])
    import functools
    monkeypatch.setattr(N, "voice_cycle", functools.partial(N.voice_cycle, champion=dict))
    return r, tmp_path


def test_select_voice_filters():
    ok = rows(2, 5.0)
    bad = rows(1, 0.4) + rows(1, 45.0) + rows(1, 5.0, src="replay") + [{"utt": "e", "asr": {"text": "hi", "audio_secs": 5}}]
    assert [x["utt"] for x in N.select_voice(ok + bad)] == ["u0", "u1"]


def test_under_floor_trains_without_voice_and_logs_minutes(env):
    r, tmp = env
    vi = fake_vi(tmp)
    rec = N.voice_cycle(r, vi, tmp, voice_source=lambda c: rows(20, 20.0), day="2026-11-24")
    assert rec["voice_used"] is False and rec["voice_min"] == pytest.approx(6.67, abs=0.01)
    assert rec["rows_voice"] == 0 and rec["verdict"] == "no_candidate"
    f = json.loads((vi / "state/decisions/20261124-asr.json").read_text())
    assert f["verdict"] == "no_candidate" and f["promotion"] == "off"


def test_voice_used_at_floor_and_gate_rejects_without_aa(env):
    r, tmp = env
    vi = fake_vi(tmp)
    seen = {}

    def trainer(man, steps, out):
        seen["rows"] = len([1 for _ in man.read_text().splitlines()])
        return {"steps": steps, "keys_ok": True}
    ev = lambda vi_, r_, adapter, proto, items: scores([4] * 12 if adapter is None else [2] * 12)  # noqa: E731
    rec = N.voice_cycle(r, vi, tmp, trainer=trainer, evaluator=ev, voice_source=lambda c: rows(45, 20.0), day="2026-11-24")
    assert rec["voice_used"] is True and seen["rows"] == 45
    assert rec["verdict"] == "would_not" and "aa_missing" in rec["failing"]


def test_would_promote_and_would_not_on_vetoes(env):
    r, tmp = env
    vi = fake_vi(tmp, aa={"gaps": {"wer_rel": 0.01}})
    trainer = lambda man, steps, out: {"steps": steps, "keys_ok": True}  # noqa: E731
    good = lambda vi_, r_, a, p, i: scores([6] * 12 if a is None else [3] * 12)  # noqa: E731
    rec = N.voice_cycle(r, vi, tmp, trainer=trainer, evaluator=good, voice_source=lambda c: rows(45, 20.0), day="2026-11-24")
    assert rec["verdict"] == "would_promote" and rec["failing"] == []

    def worse_noreg(vi_, r_, a, p, i):
        s = scores([6] * 12 if a is None else [3] * 12)
        if a is not None:
            s["wer_noreg_voxpopuli"] = 0.2
        return s
    rec = N.voice_cycle(r, vi, tmp, trainer=trainer, evaluator=worse_noreg, voice_source=lambda c: rows(45, 20.0), day="2026-11-25")
    assert rec["verdict"] == "would_not" and rec["failing"] == ["veto:noreg_voxpopuli"]
    assert (vi / "state/decisions/20261125-asr.json").exists()


def test_decision_file_has_no_text(env):
    r, tmp = env
    vi = fake_vi(tmp)
    N.voice_cycle(r, vi, tmp, voice_source=lambda c: rows(5, 20.0), day="2026-11-24")
    assert "short test sentence" not in (vi / "state/decisions/20261124-asr.json").read_text()
