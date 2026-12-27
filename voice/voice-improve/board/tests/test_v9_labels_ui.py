import http.server
import json
import pathlib
import sys
import threading
import urllib.request

LIVE = pathlib.Path.home() / "cluster/voice-live/live"
sys.path.insert(0, str(LIVE))
import labels_ui as LU  # noqa: E402


def fake_home(tmp, monkeypatch):
    s = tmp / "sessions" / "2026-11-25_10-00-00"
    s.mkdir(parents=True)
    (tmp / "logs").mkdir()
    ph = [{"id": i, "raw": f"raw words number {i}", "spoken": f"spoken words number {i}", "fallback": "x" if i == 2 else "", "start_s": i, "end_s": i + 1} for i in range(1, 6)]
    (s / "transcript.json").write_text(json.dumps({"phrases": ph}))
    (tmp / "logs" / "telemetry-20261125-095900.jsonl").write_text("\n".join(json.dumps({"type": "utt", "id": p["id"], "raw": p["raw"]}) for p in ph))
    monkeypatch.setattr(LU, "HOME", tmp)
    monkeypatch.setattr(LU, "COACH", tmp / "coach")
    return s.name


def test_five_buttons_write_rows(tmp_path, monkeypatch):
    name = fake_home(tmp_path, monkeypatch)
    for k in LU.KINDS:
        txt = "the user's edit" if k in LU.TEXT_KINDS else None
        safe = LU.write_signal(name, 3, k, txt)
        assert safe["utt"] == "20261125-095900-3" and "text" not in safe
    rows = [json.loads(x) for x in LU.signals_path().read_text().splitlines()]
    assert [r["kind"] for r in rows] == list(LU.KINDS)
    assert all(r["utt"] == "20261125-095900-3" for r in rows)
    assert [r["text"] for r in rows if "text" in r] == ["the user's edit", "the user's edit"]
    assert oct(LU.signals_path().stat().st_mode & 0o777) == "0o600"
    assert LU.given()[f"{name}:3"] == list(LU.KINDS)
    for bad in (("../x", 1, "good"), (name, 1, "love"), (name, "a", "good"), (name, 1, "fix_text")):
        try:
            LU.write_signal(*bad)
            assert False, bad
        except ValueError:
            pass


def test_unresolved_tag_keeps_row_with_null_utt(tmp_path, monkeypatch):
    name = fake_home(tmp_path, monkeypatch)
    (tmp_path / "logs" / "telemetry-20261125-095900.jsonl").unlink()
    assert LU.write_signal(name, 1, "good")["utt"] is None


def test_label20_least_certain_first_and_skips_labelled(tmp_path, monkeypatch):
    name = fake_home(tmp_path, monkeypatch)
    LU.write_signal(name, 4, "good")
    items = LU.label20(20)
    assert [i["pid"] for i in items][0] == 2
    assert 4 not in [i["pid"] for i in items] and len(items) == 4
    assert len(LU.label20(2)) == 2


def _call(practice, method, path, body=b""):
    import socket
    c, srv = socket.socketpair()
    c.sendall(f"{method} {path} HTTP/1.1\r\nHost: x\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode() + body)
    got = []

    def rd():
        buf = b""
        while True:
            x = c.recv(65536)
            if not x:
                break
            buf += x
        got.append(buf)
    t = threading.Thread(target=rd)
    t.start()
    practice.H(srv, ("127.0.0.1", 0), None)
    srv.close()
    t.join(20)
    data = got[0]
    head, _, payload = data.partition(b"\r\n\r\n")
    return int(head.split()[1]), payload


def test_http_button_writes_one_signal_row(tmp_path, monkeypatch):
    import practice
    name = fake_home(tmp_path, monkeypatch)
    monkeypatch.setattr(practice, "SESS", tmp_path / "sessions")
    k = practice.TOK
    code, out = _call(practice, "POST", f"/api/signal?k={k}&session={name}&pid=2&kind=voice_bad", b"{}")
    assert code == 200 and json.loads(out)["utt"] == "20261125-095900-2"
    code, out = _call(practice, "GET", f"/api/labels?k={k}&session={name}")
    assert json.loads(out) == {f"{name}:2": ["voice_bad"]}
    assert b"Label 20" in _call(practice, "GET", f"/?k={k}")[1]
    assert b"api/label20" in _call(practice, "GET", f"/label20?k={k}")[1]
    assert _call(practice, "POST", f"/api/signal?k={k}&session={name}&pid=2&kind=nope", b"{}")[0] == 400
    assert _call(practice, "POST", f"/api/signal?k=wrong&session={name}&pid=2&kind=good", b"{}")[0] == 403
    rows = [json.loads(x) for x in LU.signals_path().read_text().splitlines()]
    print("signal rows:", len(rows), "ids:", [(r["utt"], r["kind"]) for r in rows])
    assert len(rows) == 1


def test_ab_list_and_sheet(tmp_path, monkeypatch):
    fake_home(tmp_path, monkeypatch)
    d = tmp_path / "coach" / "data" / "labels" / "sheetA"
    d.mkdir(parents=True)
    (d / "sheet.html").write_text("<html><body><main>x</main><script>const ID='sheetA'</script></body></html>")
    (d / "items.jsonl").write_text('{"item":"sheetA-01"}\n{"item":"sheetA-02"}\n')
    assert LU.ab_list() == [{"id": "sheetA", "items": 2, "labelled": 0}]
    assert "vlsend" in LU.ab_sheet("sheetA") and LU.ab_sheet("../x") is None
