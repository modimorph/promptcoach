import base64, os, pathlib, sys, threading, time
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import vi_client
from test_v4_capture import HIM, mk, wav


def test_touch_live_does_not_block_on_slow_disk(tmp_path, monkeypatch):
    gate = threading.Event()
    real_utime = os.utime

    def slow_utime(p, t=None):
        gate.wait(5)
        return real_utime(p, t)
    monkeypatch.setattr(vi_client.os, "utime", slow_utime)
    vi_client._FLAG = str(tmp_path / "live.flag")
    c = vi_client._Cap()
    t0 = time.perf_counter()
    c.touch_live()
    assert (time.perf_counter() - t0) < 0.05, "caller must not wait for the file IO"
    gate.set()
    for _ in range(50):
        if (tmp_path / "live.flag").exists():
            break
        time.sleep(0.02)
    assert (tmp_path / "live.flag").exists()


def test_utt_and_rid_cannot_escape_store(tmp_path):
    box, st = mk(tmp_path)
    st.handle("asr", {"utt": "../../../evil", "text": "t", "audio_b64": base64.b64encode(wav(HIM)).decode()})
    st.handle("asr", {"utt": "../x", "text": "t", "audio_b64": base64.b64encode(wav(HIM)).decode()})
    st.handle("tts", {"utt": "../x", "rid": "../../y", "text": "t", "sr": 24000,
                      "audio_b64": base64.b64encode(b"\0\0" * 2400).decode()})
    day = st.day()
    files = [p for p in tmp_path.rglob("*.vi") if p.is_file()]
    assert files and all(day in p.parents for p in files), files
    assert (day / "asr" / "_________evil.flac.vi").exists()
    assert (day / "tts" / "___x.0.flac.vi").exists()


def test_privacy_text_only_after_verified_audio(tmp_path):
    box, st = mk(tmp_path)
    st.handle("rw", {"utt": "u1", "input": "early", "output": "x"})
    st.handle("tts", {"utt": "anon-5", "text": "anon"})
    st.handle("asr", {"utt": "u1", "text": "his", "audio_b64": base64.b64encode(wav(HIM)).decode()})
    st.handle("rw", {"utt": "u1", "input": "late", "output": "y"})
    st.handle("tts", {"utt": "u1", "text": "ok", "sr": 24000})
    st.handle("rw", {"utt": "u1", "src": "stream", "input": "s", "output": "z"})
    st.handle("rw", {"utt": "u9", "engine": "stream", "input": "s", "output": "z"})
    c = st.counts
    assert c["kept_asr"] == 1 and c["kept_rw"] == 2 and c["kept_tts"] == 1, dict(c)
    assert c["dropped_unverified"] == 1 and c["dropped_stream_text"] == 2, dict(c)
    day = st.day()
    assert [r["input"] for r in box.read_jsonl(day / "rw.jsonl.vi")] == ["early", "late"]
