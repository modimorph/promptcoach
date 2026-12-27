import datetime as dt

from asrlab import linkrate, store
from conftest import fake_audio, wjsonl

HS = """2026-11-20 18:57:04: stt: code=0 12.38s chars=0
2026-11-21 10:00:00: stt: code=0 2.0s chars=50
2026-11-21 10:05:00: stt: code=0 3.0s chars=80
2026-11-21 10:10:00: stt: code=0 3.0s chars=20
2026-11-21 10:20:00: stt: code=0 3.0s chars=20
some other line"""


def test_parse_hs():
    rows = linkrate.parse_hs(HS)
    assert len(rows) == 5 and rows[0]["chars"] == 0 and rows[1]["secs"] == 2.0


def test_compute(root):
    tz = dt.datetime.now().astimezone().strftime("%z")
    tz = tz[:3] + ":" + tz[3:]
    wjsonl(root / "data/audio/stt-log.jsonl", [
        {"kind": "stage", "utt": "u1", "ts": f"2026-11-21T10:00:01.000{tz}"},
        {"kind": "claim", "utts": ["u1"], "event": "e1", "ref": "audio/2026-11-21/e1.opus", "ts": f"2026-11-21T10:00:30{tz}"},
        {"kind": "stage", "utt": "u2", "ts": f"2026-11-21T10:05:01{tz}"},
        {"kind": "orphan", "utt": "u2", "ref": "audio/2026-11-21/u-u2.opus", "raw": "x", "ts": f"2026-11-21T10:40:00{tz}"},
        {"kind": "stage", "utt": "u3", "ts": f"2026-11-21T10:20:01{tz}"},
    ])
    wjsonl(root / "data/events.jsonl", [
        {"id": "e1", "ts": f"2026-11-21T10:00:30{tz}", "source": "stt", "stt_raw": "hello", "stt_audio_ref": "audio/2026-11-21/e1.opus"},
        {"id": "e2", "ts": f"2026-11-21T10:01:30{tz}", "source": "stt"},
    ])
    fake_audio(root, "audio/2026-11-21/e1.opus")
    now = dt.datetime.fromisoformat(f"2026-11-21T10:30:00{tz}")
    r = linkrate.compute(root, linkrate.parse_hs(HS), now=now)
    assert (r["dictations"], r["linked"], r["orphan"], r["not_staged"], r["pending"]) == (4, 1, 1, 1, 1)
    assert r["rate"] == 1 / 3
    assert r["stt_events"] == 2 and r["stt_events_missing_audio"] == 1


def test_persist_dedupes(root):
    rows = linkrate.parse_hs(HS)
    linkrate.persist_hs(root, rows)
    assert len(linkrate.persist_hs(root, rows)) == 5
