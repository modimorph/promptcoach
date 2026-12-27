import datetime as dt
import json
import sys
from pathlib import Path

import pytest

EVAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EVAL))
import baseline as K  # noqa: E402


def test_pct_nearest_rank():
    assert K.pct([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 90) == 9
    assert K.pct([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 50) == 5
    assert K.pct([], 50) is None


def test_fidelity_deletion_ok_and_swap_flagged():
    assert K.fidelity_violations("so um we we went to the shop yesterday", "so we went to the shop yesterday") == []
    assert K.fidelity_violations("I don not know what you mean", "I don't know what you mean") == []
    assert K.fidelity_violations("we went to the shop", "we visited the boutique") != []


def test_rw_score_flags_formal_and_guard():
    ok = K.rw_score("the question is hard", "the question is hard")
    assert not ok["guard_fail"] and ok["formal"] == []
    bad = K.rw_score("the question is hard", "the query is difficult regarding this")
    assert bad["guard_fail"] and bad["formal"]


def test_rw_aggregate_counts():
    rows = [dict(guard_fail=True, viol=["x"], formal=["regarding"], edit=0.2, n_src=5, n_out=6, ms_server=100, ms_wall=120),
            dict(guard_fail=False, viol=[], formal=[], edit=0.0, n_src=5, n_out=5, ms_server=200, ms_wall=210)]
    a = K.rw_aggregate(rows)
    assert a["guard_fail_rate"] == 0.5 and a["fidelity_violation_rate"] == 0.5 and a["formal_words"] == 1
    assert a["compute_p90_ms"] == 200 and a["n"] == 2


def _fake_rw(system, user, max_tokens):
    return "we went to the shop", 50.0, 60.0


def test_stage_rw_runs_and_resumes(tmp_path):
    full = K.stage_rw(9, 4, None, tmp_path, call=_fake_rw)
    assert full["n"] == 4 and full["complete"]
    calls = []
    again = K.stage_rw(9, 4, None, tmp_path, call=lambda *a: calls.append(1) or _fake_rw(*a))
    assert again["n"] == 4 and not calls


def test_stage_rw_stops_at_deadline(tmp_path, monkeypatch):
    ticks = iter(range(100))
    base = dt.datetime(2026, 11, 22, 18, 0).astimezone()
    deadline = base + dt.timedelta(seconds=2)
    monkeypatch.setattr(K, "now", lambda: base + dt.timedelta(seconds=next(ticks)))
    r = K.stage_rw(8, 10, deadline, tmp_path, call=_fake_rw)
    assert r["n"] == 2 and not r["complete"]


def test_deadline_in_the_past_does_nothing(tmp_path):
    past = K.now() - dt.timedelta(minutes=1)
    r = K.stage_rw(7, 5, past, tmp_path, call=_fake_rw)
    assert r["n"] == 0 and not r["complete"]


def test_parse_deadline():
    ref = dt.datetime(2026, 11, 22, 10, 0).astimezone()
    d = K.parse_deadline("18:55", ref)
    assert (d.hour, d.minute) == (18, 55) and d.date() == ref.date()
    assert K.parse_deadline(None) is None


def test_asr_item_windows_join():
    np = pytest.importorskip("numpy")
    texts = iter(["one", "two", "three"])
    item = {"id": "x", "audio": "/x.wav", "window_s": 30, "ref": "one two three"}
    r = K.asr_item(item, call=lambda w: (next(texts), 1.0), load=lambda p: np.zeros(16000 * 70, dtype="float32"))
    assert r["hyp"] == "one two three" and abs(r["audio_s"] - 70) < 0.01 and r["secs"] == 3.0


def test_wer_aggregate_uses_textnorm():
    pytest.importorskip("numpy")
    try:
        K.asrlab()
    except ImportError:
        pytest.skip("asrlab not importable")
    rows = [{"id": "a", "hyp": "Hello, world", "secs": 1.0, "audio_s": 10.0}]
    a = K.asr_aggregate(rows, {"a": "hello world"})
    assert a["wer"] == 0.0 and abs(a["rtf"] - 0.1) < 1e-9


def test_ckpt_ignores_torn_line(tmp_path):
    p = tmp_path / "c.jsonl"
    p.write_text('{"key": "a", "v": 1}\n{"key": "b", "v"')
    c = K.Ckpt(p)
    assert c.has("a") and not c.has("b")


def test_provenance_has_hashes():
    p = K.provenance()
    assert p["manifest_sha256"] and p["sets_sha256"] and "guard.py" in p["grader_files"]


def test_every_http_call_sends_eval_header(monkeypatch):
    seen = []

    class FakeResp:
        status = 200
        def __init__(self, path): self.path = path
        def read(self, n=-1):
            if "chat" in self.path:
                return b'{"choices":[{"message":{"content":"x"}}]}'
            if "transcriptions" in self.path:
                return b'{"text":"x"}'
            return b""
        def getheader(self, k): return None

    class FakeConn:
        def __init__(self, *a, **k): self.path = ""
        def request(self, method, path, body=None, headers=None):
            self.path = path
            seen.append((path, dict(headers or {})))
        def getresponse(self):
            r = FakeResp(self.path)
            if "/tts" in self.path:
                chunks = [b"\0\0" * 8, b""]
                r.read = lambda n=-1: chunks.pop(0)
            return r
        def close(self): pass

    monkeypatch.setattr(K.http.client, "HTTPConnection", FakeConn)
    K.rw_call("s", "u", 8)
    K.asr_call(b"RIFF")
    K.tts_call("hi")
    assert len(seen) == 3
    for path, h in seen:
        assert h.get("X-VL-Src") == "eval", path
