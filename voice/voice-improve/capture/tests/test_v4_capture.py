import base64, io, json, os, pathlib, sys, tempfile, threading, time, types, urllib.request
import numpy as np, pytest, soundfile as sf
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from vi_crypto import Box, load_key
import collector


def wav(a, sr=16000):
    b = io.BytesIO(); sf.write(b, a, sr, format="WAV", subtype="PCM_16"); return b.getvalue()


class FakeFilter:
    thr = 0.5
    err = ""
    def score(self, a):
        return 0.9 if float(np.sqrt(np.mean(a ** 2))) > 0.05 else 0.1


def mk(tmp):
    box = Box(load_key(tmp / "k", create=True))
    return box, collector.Store(tmp / "cap", box, FakeFilter())


def drain(st):
    for _ in range(200):
        if st.q.empty():
            time.sleep(0.05); return
        time.sleep(0.02)


HIM = (np.random.RandomState(1).randn(32000) * 0.2).astype(np.float32)
OTHER = (np.random.RandomState(2).randn(32000) * 0.01).astype(np.float32)


def test_roundtrip_and_key(tmp_path):
    k = load_key(tmp_path / "k", create=True)
    assert oct(os.stat(tmp_path / "k").st_mode & 0o777) == "0o600"
    b = Box(k)
    b.write_file(tmp_path / "a.vi", b"secret words")
    assert b.read_file(tmp_path / "a.vi") == b"secret words"
    assert b"secret" not in (tmp_path / "a.vi").read_bytes()
    b.append_jsonl(tmp_path / "x.jsonl.vi", {"t": "hello"}); b.append_jsonl(tmp_path / "x.jsonl.vi", {"t": "two"})
    assert [r["t"] for r in b.read_jsonl(tmp_path / "x.jsonl.vi")] == ["hello", "two"]
    assert b"hello" not in (tmp_path / "x.jsonl.vi").read_bytes()


def test_copied_file_unreadable_without_key(tmp_path):
    b = Box(load_key(tmp_path / "k1", create=True)); b.write_file(tmp_path / "a.vi", b"abc")
    other = Box(load_key(tmp_path / "k2", create=True))
    with pytest.raises(Exception):
        other.read_file(tmp_path / "a.vi")
    (tmp_path / "k1").chmod(0o644)
    with pytest.raises(PermissionError):
        load_key(tmp_path / "k1")


def test_filter_drops_nonhim_everywhere(tmp_path):
    box, st = mk(tmp_path)
    st.handle("asr", {"utt": "t-1", "text": "his words", "audio_b64": base64.b64encode(wav(HIM)).decode()})
    st.handle("asr", {"utt": "t-2", "text": "other person words", "audio_b64": base64.b64encode(wav(OTHER)).decode()})
    st.handle("rw", {"utt": "t-2", "input": "other person words", "output": "x"})
    st.handle("rw", {"utt": "t-1", "input": "his words", "output": "y"})
    st.handle("asr", {"utt": "t-3", "text": "no audio"})
    day = st.day()
    assert (day / "asr" / "t-1.flac.vi").exists() and not (day / "asr" / "t-2.flac.vi").exists()
    assert [r["utt"] for r in box.read_jsonl(day / "asr.jsonl.vi")] == ["t-1"]
    assert [r["utt"] for r in box.read_jsonl(day / "rw.jsonl.vi")] == ["t-1"]
    c = json.loads((day / "counts.json").read_text())
    assert c["dropped_nonhim"] == 1 and c["dropped_nonhim_linked"] == 1 and c["dropped_filter_unavailable"] == 1
    assert b"other person" not in b"".join(p.read_bytes() for p in day.rglob("*") if p.is_file())
    dec = Box(load_key(tmp_path / "k")).read_file(day / "asr" / "t-1.flac.vi")
    a, sr = sf.read(io.BytesIO(dec)); assert sr == 16000 and len(a) == 32000


def test_private_drops_all(tmp_path):
    box, st = mk(tmp_path)
    (st.root / "private.flag").touch()
    st.handle("rw", {"utt": "p-1", "input": "a", "output": "b"})
    st.handle("tts", {"utt": "p-1", "text": "b"})
    assert not (st.day() / "rw.jsonl.vi").exists()
    (st.root / "private.flag").unlink()
    st.handle("rw", {"utt": "p-2", "input": "a", "output": "b", "private": True})
    assert not (st.day() / "rw.jsonl.vi").exists()


def test_write_cost_under_5ms(tmp_path):
    box, st = mk(tmp_path)
    a = base64.b64encode(wav((np.random.randn(16000 * 9) * 0.2).astype(np.float32))).decode()
    ts = []
    for i in range(20):
        t0 = time.perf_counter(); st.handle("asr", {"utt": f"c-{i}", "text": "w", "audio_b64": a}); ts.append((time.perf_counter() - t0) * 1e3)
    seal = []
    for i in range(50):
        t0 = time.perf_counter(); box.append_jsonl(tmp_path / "z.vi", {"i": i, "text": "x" * 200}); seal.append((time.perf_counter() - t0) * 1e3)
    print("asr record ms p50", sorted(ts)[10], "jsonl line ms p50", sorted(seal)[25])
    assert sorted(seal)[25] < 5 and sorted(ts)[10] < 50


def test_client_never_blocks_or_raises_when_collector_down():
    import vi_client
    vi_client.URL = "http://127.0.0.1:9"
    c = vi_client._Cap()
    t0 = time.perf_counter()
    for i in range(300):
        c.event("rw", f"u-{i}", input="x")
    assert time.perf_counter() - t0 < 1.0
    time.sleep(0.5)
    assert c.dropped > 0


def test_asr_request_survives_logger_failure():
    sys.path.insert(0, str(pathlib.Path.home() / "cluster/voice-live/pc"))
    import asr_server
    from http.server import ThreadingHTTPServer
    class Boom:
        def audio(self, *a, **k): raise RuntimeError("log down")
        def touch_live(self): raise RuntimeError("log down")
    asr_server.CAP = Boom()
    asr_server.M = types.SimpleNamespace(transcribe=lambda a, language=None, context=None: "ok text")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), asr_server.H); port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    bnd = "BND"; body = (f'--{bnd}\r\nContent-Disposition: form-data; name="file"; filename="p.wav"\r\n\r\n'.encode() + wav(HIM) + f"\r\n--{bnd}--\r\n".encode())
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/audio/transcriptions", body, {"Content-Type": f"multipart/form-data; boundary={bnd}", "X-VL-Utt": "z-1"})
    assert json.loads(urllib.request.urlopen(req, timeout=5).read())["text"] == "ok text"
    srv.shutdown()


def test_rw_proxy_capture_swallows_errors():
    import importlib.util
    spec = importlib.util.spec_from_file_location("rwp", str(pathlib.Path.home() / "cluster/voice-live/pc/rw_proxy.py"))
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    class Boom:
        def event(self, *a, **k): raise RuntimeError("down")
        def touch_live(self): raise RuntimeError("down")
    m.CAP = Boom()
    h = m.make_handler("127.0.0.1", 1)
    obj = h.__new__(h); obj.headers = {}
    obj._capture("u-1", b'{"messages":[]}', b"not json", 200, 5.0)


def test_purge_and_lineage(tmp_path):
    import datetime, purge, lineage
    box, st = mk(tmp_path)
    old = (datetime.date.today() - datetime.timedelta(days=40)).isoformat()
    older = (datetime.date.today() - datetime.timedelta(days=100)).isoformat()
    for d in (old, older):
        (st.root / "raw" / d / "asr").mkdir(parents=True)
        box.write_file(st.root / "raw" / d / "asr" / f"o-{d}.flac.vi", b"x")
        box.append_jsonl(st.root / "raw" / d / "rw.jsonl.vi", {"utt": "q"})
    (st.root / "keep").mkdir(exist_ok=True); (st.root / "keep" / "g.vi").write_bytes(b"k")
    lineage.add("adapter", "a1", [f"o-{old}", "zzz"], root=st.root)
    lineage.add("dataset", "d1", ["other"], root=st.root)
    rep = purge.run(st.root)
    assert rep["audio_files"] == 2
    assert not list((st.root / "raw" / old / "asr").glob("*"))
    assert (st.root / "raw" / old / "rw.jsonl.vi").exists()
    assert not (st.root / "raw" / older).exists()
    assert (st.root / "keep" / "g.vi").exists()
    assert [h["id"] for h in rep["artefacts_still_holding_purged"]] == ["a1"]


def test_join_counts(tmp_path):
    import join, datetime
    box, st = mk(tmp_path)
    day = datetime.date.today().isoformat()
    ep = time.time()
    inbox = tmp_path / "inbox"; inbox.mkdir()
    rows = [{"type": "session"}] + [{"type": "utt", "id": i, "spoken": f"sp {i}", "fallback": "" if i else "start chunk (spoken at once)", "epoch_asr_final": ep + i} for i in range(4)]
    (inbox / "telemetry-T1.jsonl").write_text("\n".join(json.dumps(r) for r in rows))
    for i in range(1, 4):
        st.handle("asr", {"utt": f"T1-{i}", "text": "his", "audio_b64": base64.b64encode(wav(HIM)).decode()})
        st.handle("rw", {"utt": f"T1-{i}", "input": "a", "output": f"sp {i}", "t_epoch": ep + i})
    st.handle("tts", {"utt": "anon-1", "anon": True, "text": "sp 2", "t_epoch": ep + 2.5})
    out, stats = join.build(st.root, day, box, inbox)
    assert stats["telemetry_utts"] == 4 and stats["joined_from_telemetry"] == 4
    assert stats["expected_rw"] == 3 and stats["with_rw"] == 3 and stats["tts_matched"] == 0
    assert not list(inbox.glob("*.jsonl"))
    assert list((st.root / "inbox_sealed").glob("*.vi"))
