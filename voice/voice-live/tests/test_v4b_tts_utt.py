import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "live"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import live  # noqa: E402
import tts_remote  # noqa: E402
from test_tts_remote import FakeServer  # noqa: E402


def test_utt_src_private_sent_in_ws_message(monkeypatch):
    s = FakeServer()
    t = tts_remote.RemoteTTS(url=s.url(), ping_s=60)
    monkeypatch.delenv("VOICE_LIVE_PRIVATE", raising=False)
    list(t.generate_audio_stream(None, "Hi.", **live._tts_cap(t, "tagA", 7)))
    list(t.generate_audio_stream(None, "Ready."))
    monkeypatch.setenv("VOICE_LIVE_PRIVATE", "1")
    list(t.generate_audio_stream(None, "Secret.", **live._tts_cap(t, "tagA", 8)))
    tts = [m for m in s.got if "text" in m]
    assert tts[0]["utt"] == "tagA-7" and tts[0]["src"] == "live" and "private" not in tts[0], tts[0]
    assert "utt" not in tts[1] and "src" not in tts[1], tts[1]
    assert tts[2]["utt"] == "tagA-8" and tts[2]["private"] is True, tts[2]
    t.close()


def test_local_pocket_gets_no_kwargs():
    class Pocket:
        pass
    assert live._tts_cap(Pocket(), "tagA", 1) == {}
