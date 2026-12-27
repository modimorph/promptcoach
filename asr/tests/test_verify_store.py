import hashlib
import json

from asrlab import store, verify
from conftest import fake_audio, wjsonl


def seed(root):
    wjsonl(root / "data/events.jsonl", [
        {"id": f"e{i}", "ts": f"2026-11-21T10:0{i}:00+03:00", "source": "stt", "stt_raw": f"raw text {i}",
         "stt_audio_ref": f"audio/2026-11-21/e{i}.opus", "final_text": f"Raw text {i}.", "decision": "approve"} for i in range(4)])
    wjsonl(root / "data/audio/stt-log.jsonl", [{"kind": "orphan", "utt": "zz", "ref": "audio/2026-11-21/u-zz.opus",
                                                 "raw": "orphan words", "staged_at": "2026-11-21T11:00:00+03:00"}])
    for i in range(4):
        fake_audio(root, f"audio/2026-11-21/e{i}.opus")
    fake_audio(root, "audio/2026-11-21/u-zz.opus")


def test_clips(root):
    seed(root)
    cs = store.clips(root)
    assert [c["key"] for c in cs] == ["e0", "e1", "e2", "e3", "u-zz"]
    assert cs[-1]["linked"] is False and cs[-1]["raw"] == "orphan words"


def test_verify_session(root, monkeypatch):
    seed(root)
    monkeypatch.setattr(verify, "duration", lambda p: 3.0)
    monkeypatch.setattr(verify, "edit_inline", lambda t: "orphan words fixed")
    keys = iter(["", "x", "s", "e", "q"])
    st = verify.run(root, 10, ask=lambda _: next(keys), play=False)
    g = store.gold(root)
    assert st["verified"] == 1 and st["unusable"] == 1 and st["skipped"] == 1 and st["corrected"] == 1
    assert g["u-zz"]["gold"] == "orphan words" and g["e3"]["status"] == "unusable"
    assert g["e1"]["gold"] == "orphan words fixed" and g["e1"]["stt_raw"] == "raw text 1"
    assert oct((root / "data/asr/gold.jsonl").stat().st_mode)[-3:] == "600"
    assert "e2" not in g
    assert [c["key"] for c in verify.queue(root, 10)] == ["e2", "e0"]


def test_heldout_lock(root):
    seed(root)
    keys = [f"k{i}" for i in range(40)]
    wjsonl(store.gold_path(root), [{"key": k, "audio_ref": f"audio/x/{k}.opus", "stt_raw": "a", "gold": "a b",
                                    "status": "verified"} for k in keys])
    lock = store.heldout_lock(root)
    want = {k for k in keys if store.is_heldout(k)}
    assert set(lock["keys"]) == want and 0 < len(want) < 20 and not lock["violations"]
    k0 = sorted(want)[0]
    store.append_jsonl(store.gold_path(root), {"key": k0, "audio_ref": "x", "stt_raw": "a", "gold": "changed", "status": "corrected"})
    lock2 = store.heldout_lock(root)
    assert lock2["violations"] == [f"changed {k0}"]
    saved = json.loads((root / "data/asr/heldout.lock.json").read_text())
    assert saved["keys"][k0] == hashlib.sha256(b"a b").hexdigest()
