import base64, os, pathlib, sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import collector  # noqa: E402
from test_v4_capture import HIM, OTHER, mk, wav  # noqa: E402


def b64(a):
    return base64.b64encode(wav(a)).decode()


def files(day):
    return sorted(str(p.relative_to(day)) for p in day.rglob("*") if p.is_file() and p.name not in ("counts.json", "dropped_utts.txt"))


def test_early_text_kept_after_his_verdict(tmp_path):
    box, st = mk(tmp_path)
    st.handle("rw", {"utt": "s-1", "input": "early in", "output": "early out"})
    st.handle("tts", {"utt": "s-1", "rid": 3, "text": "early tts", "sr": 24000})
    day = st.day()
    assert not (day / "rw.jsonl.vi").exists() and not (day / "tts.jsonl.vi").exists()
    assert len(st.held) == 1
    st.handle("asr", {"utt": "s-1", "text": "his", "audio_b64": b64(HIM)})
    assert [r["input"] for r in box.read_jsonl(day / "rw.jsonl.vi")] == ["early in"]
    assert [r["text"] for r in box.read_jsonl(day / "tts.jsonl.vi")] == ["early tts"]
    assert len(st.held) == 0 and st.held_bytes == 0
    assert st.counts["released_rw"] == 1 and st.counts["released_tts"] == 1


def test_early_text_dropped_when_verdict_fails(tmp_path):
    box, st = mk(tmp_path)
    st.handle("rw", {"utt": "s-2", "input": "other in", "output": "other out"})
    st.handle("tts", {"utt": "s-2", "text": "other tts", "audio_b64": base64.b64encode(b"\0\0" * 2400).decode()})
    st.handle("asr", {"utt": "s-2", "text": "other", "audio_b64": b64(OTHER)})
    st.handle("rw", {"utt": "s-2", "input": "late other", "output": "z"})
    day = st.day()
    assert files(day) == [], files(day)
    assert len(st.held) == 0 and st.held_bytes == 0
    assert st.counts["dropped_nonhim"] == 1 and st.counts["dropped_nonhim_linked"] == 3, dict(st.counts)


def test_held_text_expires_without_verdict(tmp_path):
    box, st = mk(tmp_path)
    st.hold("rw", {"utt": "s-3", "input": "x"}, "s-3", now=100.0)
    st.expire(now=100.0 + collector.HOLD_S - 1)
    assert len(st.held) == 1
    st.expire(now=100.0 + collector.HOLD_S + 0.1)
    assert len(st.held) == 0 and st.held_bytes == 0 and st.counts["dropped_unverified"] == 1
    st.handle("asr", {"utt": "s-3", "text": "his", "audio_b64": b64(HIM)})
    assert not (st.day() / "rw.jsonl.vi").exists()


def test_anon_stream_and_private_never_held(tmp_path):
    box, st = mk(tmp_path)
    st.handle("tts", {"utt": "anon-9", "text": "a"})
    st.handle("rw", {"utt": "s-4", "src": "stream", "input": "a"})
    st.handle("rw", {"utt": "s-4", "private": True, "input": "a"})
    assert len(st.held) == 0
    st.handle("rw", {"utt": "s-5", "input": "a"})
    (st.root / "private.flag").touch()
    st.handle("asr", {"utt": "s-5", "text": "his", "audio_b64": b64(HIM)})
    assert files(st.day()) == [], files(st.day())
    assert len(st.held) == 0


def test_hold_caps_drop_oldest(tmp_path, monkeypatch):
    monkeypatch.setattr(collector, "HOLD_MAX_UTTS", 3)
    box, st = mk(tmp_path)
    for i in range(5):
        st.handle("rw", {"utt": f"c-{i}", "input": "x"})
    assert list(st.held) == ["c-2", "c-3", "c-4"] and st.counts["dropped_hold_overflow"] == 2
    monkeypatch.setattr(collector, "HOLD_MAX_BYTES", 2000)
    st.handle("tts", {"utt": "c-9", "text": "t", "audio_b64": "A" * 5000})
    assert "c-9" not in st.held and st.held_bytes <= 2000
