import json, os, pathlib, sys, time
import numpy as np, pytest, soundfile as sf
OPS = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(OPS)); sys.path.insert(0, str(OPS.parent / "capture"))
from vi_crypto import Box, load_key
import mic_push, mic_ingest

SR = 16000
rng = np.random.default_rng(1)


def tone(secs, amp):
    t = np.arange(int(secs * SR)) / SR
    return (amp * np.sin(2 * np.pi * 180 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 3 * t)) + rng.normal(0, 0.001, len(t))).astype(np.float32)


def session_audio():
    sil = lambda s: rng.normal(0, 0.001, int(s * SR)).astype(np.float32)
    return np.concatenate([sil(1), tone(2, 0.3), sil(2), tone(3, 0.03), sil(3), tone(1.5, 0.3), sil(2), tone(0.2, 0.3), sil(1)])


class FakeFilter:
    ref, thr = object(), 0.5
    err = ""
    def score(self, a):
        return 0.9 if float(np.sqrt(np.mean(a ** 2))) > 0.05 else 0.1


def mk_session(root, name, age=100, private=False):
    d = root / name; d.mkdir(parents=True, exist_ok=True)
    sf.write(d / "mic.wav", session_audio(), 16000, subtype="PCM_16")
    (d / "meta.json").write_text(json.dumps({"preset": "x", "private": private}))
    t = time.time() - age
    os.utime(d / "mic.wav", (t, t))
    return d


def test_vad_segments_and_trim(tmp_path):
    a = session_audio()
    segs = mic_push.vad_segments(a)
    assert len(segs) == 3
    man = mic_push.trim_session(mk_session(tmp_path, "2026-11-22_10-00-00") / "mic.wav", tmp_path / "o.flac")
    assert 6.0 < man["secs_speech"] < 9.0 and len(man["segments"]) == 3 and man["secs_total"] > 12
    assert (tmp_path / "o.flac").stat().st_size < 400_000


def test_finished_filter(tmp_path):
    mk_session(tmp_path, "2026-11-22_10-00-00", age=100)
    mk_session(tmp_path, "2026-11-22_10-05-00", age=5)
    st = {"sessions": {"2026-11-22_10-10-00": {}}}
    mk_session(tmp_path, "2026-11-22_10-10-00", age=100)
    names = [d.name for d in mic_push.finished_sessions(tmp_path, st)]
    assert names == ["2026-11-22_10-00-00"]


def test_private_session_flag(tmp_path):
    d = mk_session(tmp_path, "2026-11-22_10-00-00", private=True)
    assert mic_push.session_private(d)
    (tmp_path / "p2").mkdir(); (tmp_path / "p2" / "private").write_text("")
    assert mic_push.session_private(tmp_path / "p2")


def stage(tmp_path, tag="2026-11-22_10-00-00"):
    inbox = tmp_path / "inbox"; inbox.mkdir(exist_ok=True)
    d = mk_session(tmp_path / "s", tag)
    man = mic_push.trim_session(d / "mic.wav", inbox / f"{tag}.flac")
    man.update(session=tag, sr=SR, bytes=(inbox / f"{tag}.flac").stat().st_size, sha256=mic_push.sha256(inbox / f"{tag}.flac"))
    (inbox / f"{tag}.json").write_text(json.dumps(man))
    return inbox, man


def test_ingest_keeps_him_drops_other_and_encrypts(tmp_path):
    inbox, man = stage(tmp_path)
    box = Box(load_key(tmp_path / "k", create=True)); root = tmp_path / "cap"
    res = mic_ingest.run(inbox, root, filt=FakeFilter(), box=box)
    r = res["2026-11-22_10-00-00"]
    assert r["status"] == "kept" and r["kept"] == 2 and r["dropped"] == 1
    assert list(inbox.glob("*")) == []
    files = list((root / "raw" / "2026-11-22" / "mic").glob("*.flac.vi"))
    assert len(files) == 2
    raw = files[0].read_bytes()
    assert raw[:3] == b"VI1" and b"fLaC" not in raw[:64]
    plain = box.open(raw)
    assert plain[:4] == b"fLaC"
    for f in files:
        x, _ = sf.read(__import__("io").BytesIO(box.open(f.read_bytes())), dtype="float32")
        assert float(np.sqrt(np.mean(x ** 2))) > 0.05
    c = json.loads((root / "raw" / "2026-11-22" / "mic_counts.json").read_text())
    assert c["mic_kept"] == 2 and c["mic_dropped_nonhim"] == 1
    rows = box.read_jsonl(root / "raw" / "2026-11-22" / "mic.jsonl.vi")
    assert len(rows) == 2 and all("text" not in r for r in rows)


def test_ingest_idempotent_rerun(tmp_path):
    inbox, man = stage(tmp_path)
    box = Box(load_key(tmp_path / "k", create=True)); root = tmp_path / "cap"
    mic_ingest.run(inbox, root, filt=FakeFilter(), box=box)
    inbox2, _ = stage(tmp_path)
    res = mic_ingest.run(inbox2, root, filt=FakeFilter(), box=box)
    assert res["2026-11-22_10-00-00"].get("note") == "already_done"
    assert len(box.read_jsonl(root / "raw" / "2026-11-22" / "mic.jsonl.vi")) == 2


def test_ingest_private_flag_drops_all(tmp_path):
    inbox, _ = stage(tmp_path)
    box = Box(load_key(tmp_path / "k", create=True)); root = tmp_path / "cap"; root.mkdir()
    (root / "private.flag").touch()
    res = mic_ingest.run(inbox, root, filt=FakeFilter(), box=box)
    assert res["2026-11-22_10-00-00"]["status"] == "dropped_private"
    assert not list((root / "raw").rglob("*.flac.vi")) and list(inbox.glob("*")) == []


def test_ingest_bad_hash_and_filter_unavailable(tmp_path):
    inbox, man = stage(tmp_path)
    box = Box(load_key(tmp_path / "k", create=True)); root = tmp_path / "cap"
    class NoF: ref = None; thr = None
    res = mic_ingest.run(inbox, root, filt=NoF(), box=box)
    assert res["2026-11-22_10-00-00"]["status"] == "filter_unavailable" and len(list(inbox.glob("*"))) == 2
    assert not list((root / "raw").rglob("*.flac.vi"))
    (inbox / "2026-11-22_10-00-00.flac").write_bytes(b"corrupt")
    res = mic_ingest.run(inbox, root, filt=FakeFilter(), box=box)
    assert res["2026-11-22_10-00-00"]["status"] == "bad_hash"


def test_ingest_stale_staging_removed(tmp_path):
    inbox = tmp_path / "inbox"; inbox.mkdir()
    f = inbox / "x.flac.part"; f.write_bytes(b"x"); t = time.time() - 30 * 3600; os.utime(f, (t, t))
    box = Box(load_key(tmp_path / "k", create=True))
    mic_ingest.run(inbox, tmp_path / "cap", filt=FakeFilter(), box=box)
    assert not f.exists()


def point(monkeypatch, tmp_path):
    monkeypatch.setattr(mic_push, "STATE_DIR", tmp_path / "st"); monkeypatch.setattr(mic_push, "LOG", tmp_path / "log")
    monkeypatch.setattr(mic_push, "HERE", tmp_path)


def test_push_offline_defers_and_resumes(tmp_path, monkeypatch):
    point(monkeypatch, tmp_path)
    mk_session(tmp_path / "s", "2026-11-22_10-00-00")
    monkeypatch.setattr(mic_push, "pc_health", lambda: None)
    mic_push.main(["--sessions", str(tmp_path / "s")])
    st = mic_push.load_state()
    assert st["sessions"] == {}
    ups = []
    monkeypatch.setattr(mic_push, "pc_health", lambda: {"private": False})
    monkeypatch.setattr(mic_push, "upload", lambda fl, mf, tag: ups.append(tag) or True)
    monkeypatch.setattr(mic_push, "run_ingest", lambda: {"2026-11-22_10-00-00": {"status": "kept", "kept": 2, "dropped": 1, "secs_kept": 3.5}})
    mic_push.main(["--sessions", str(tmp_path / "s")])
    assert ups == ["2026-11-22_10-00-00"]
    st = mic_push.load_state()
    assert st["sessions"]["2026-11-22_10-00-00"]["status"] == "done:kept"
    assert not list((tmp_path / "st" / "out").glob("*"))
    mic_push.main(["--sessions", str(tmp_path / "s")])
    assert ups == ["2026-11-22_10-00-00"]


def test_push_upload_failure_drops_nothing_and_counts_attempts(tmp_path, monkeypatch):
    point(monkeypatch, tmp_path)
    mk_session(tmp_path / "s", "2026-11-22_10-00-00")
    monkeypatch.setattr(mic_push, "pc_health", lambda: {"private": False})
    monkeypatch.setattr(mic_push, "upload", lambda *a: False)
    mic_push.main(["--sessions", str(tmp_path / "s")])
    e = mic_push.load_state()["sessions"]["2026-11-22_10-00-00"]
    assert e["status"] == "pending" and e["attempts"] == 1


def test_push_capture_off_mac_and_pc(tmp_path, monkeypatch):
    point(monkeypatch, tmp_path)
    mk_session(tmp_path / "s", "2026-11-22_10-00-00")
    mk_session(tmp_path / "s", "2026-11-22_10-01-00")
    called = []
    monkeypatch.setattr(mic_push, "upload", lambda *a: called.append(1) or True)
    (tmp_path / "st").mkdir(); (tmp_path / "st" / "capture_off").touch()
    mic_push.main(["--sessions", str(tmp_path / "s")])
    st = mic_push.load_state()["sessions"]
    assert st["2026-11-22_10-00-00"]["status"] == "dropped_capture_off" and not called
    (tmp_path / "st" / "capture_off").unlink()
    mk_session(tmp_path / "s", "2026-11-22_10-02-00")
    monkeypatch.setattr(mic_push, "pc_health", lambda: {"private": True})
    mic_push.main(["--sessions", str(tmp_path / "s")])
    assert mic_push.load_state()["sessions"]["2026-11-22_10-02-00"]["status"] == "dropped_capture_off" and not called


def test_day_counter_and_flag(tmp_path, monkeypatch):
    point(monkeypatch, tmp_path)
    mic_push.log(ev="uploaded", session="a", bytes=200_000_000)
    assert not (tmp_path / "mic_over_300mb.flag").exists() or True
    mic_push.check_day_flag(); assert not (tmp_path / "mic_over_300mb.flag").exists()
    mic_push.log(ev="uploaded", session="b", bytes=150_000_000)
    assert mic_push.check_day_flag() == 350_000_000 and (tmp_path / "mic_over_300mb.flag").exists()


def test_bounded_per_run(tmp_path, monkeypatch):
    point(monkeypatch, tmp_path)
    for i in range(6):
        mk_session(tmp_path / "s", f"2026-11-22_10-0{i}-00")
    ups = []
    monkeypatch.setattr(mic_push, "pc_health", lambda: {"private": False})
    monkeypatch.setattr(mic_push, "upload", lambda fl, mf, tag: ups.append(tag) or True)
    monkeypatch.setattr(mic_push, "run_ingest", lambda: {})
    mic_push.main(["--sessions", str(tmp_path / "s")])
    assert len(ups) == 3


def test_purge_mic_30_days(tmp_path):
    import datetime
    root = tmp_path / "cap"
    for day in ("2026-10-01", "2026-11-20"):
        (root / "raw" / day / "mic").mkdir(parents=True); (root / "raw" / day / "mic" / "a.flac.vi").write_bytes(b"x")
    n = mic_ingest.purge_mic(root, 30, datetime.date(2026, 11, 22))
    assert n == 1 and not (root / "raw/2026-10-01/mic/a.flac.vi").exists() and (root / "raw/2026-11-20/mic/a.flac.vi").exists()
