import csv
import json

import numpy as np
import pytest

from tts import ab_sheet, promote_voice as PV


def _audio(off):
    return {i: (np.full(1600, off + i * 0.001, np.float32), 16000) for i in range(12)}


def test_sheet_is_blind_balanced_and_tally_matches_key(tmp_path):
    r = ab_sheet.build_sheet(_audio(0.1), _audio(0.2), tmp_path, n=10, seed=3)
    rows = list(csv.DictReader(open(r["sheet"])))
    assert len(rows) == 10 and set(rows[0]) == {"pair", "a", "b", "pick"}
    assert len(list(tmp_path.glob("pair_*.wav"))) == 20
    assert "challenger" not in open(r["sheet"]).read()
    key = json.loads(open(r["key"]).read())["pairs"]
    assert 0 < sum(v["challenger"] == "A" for v in key.values()) < 10
    assert ab_sheet.tally(r["sheet"], r["key"]) == {"k": 0, "n": 0}
    for row in rows:
        row["pick"] = key[row["pair"]]["challenger"]
    rows[0]["pick"] = ""
    with open(r["sheet"], "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["pair", "a", "b", "pick"]); w.writeheader(); w.writerows(rows)
    assert ab_sheet.tally(r["sheet"], r["key"]) == {"k": 9, "n": 9}


def test_sheet_needs_enough_shared_texts(tmp_path):
    with pytest.raises(ValueError):
        ab_sheet.build_sheet({i: (np.zeros(10), 16000) for i in range(5)}, _audio(0.2), tmp_path)


def _s1(**kw):
    d = {"challenger_id": "v2", "voice_path": "C:/v/v2.safetensors", "date": "20261126", "scorer": "wavlm",
         "picks": {"k": 8, "n": 10}, "candidates": {"challengers": [{"sim2_mean": 0.7, "tts_wer": 0.02}]}}
    d.update(kw)
    return d


def test_swap_writes_champion_and_confirms(tmp_path):
    ch = tmp_path / "champion.json"
    ch.write_text(json.dumps({"id": "v1", "voice": "x"}))
    calls = []

    def post(url):
        calls.append(url)
        return {"ok": True, "changed": len(calls) > 1, "voice_id": "v1" if len(calls) == 1 else "v2"}
    r = PV.swap(_s1(), champion=ch, url="http://h/reload_voice", post=post)
    assert r["voice_id"] == "v2" and len(calls) == 2
    assert json.loads(ch.read_text())["id"] == "v2" and json.loads(ch.read_text())["picks"] == {"k": 8, "n": 10}
    assert json.loads((tmp_path / "champion.json.prev").read_text())["id"] == "v1"


@pytest.mark.parametrize("picks", [None, {"k": 9, "n": 9}, {"k": 11, "n": 10}])
def test_no_promotion_without_ten_labelled_pairs(tmp_path, picks):
    ch = tmp_path / "champion.json"
    with pytest.raises(PV.Stop):
        PV.swap(_s1(picks=picks), champion=ch, url="u", post=lambda u: pytest.fail("no http before the picks check"))
    assert not ch.exists()


def test_absent_endpoint_stops_before_any_write(tmp_path):
    ch = tmp_path / "champion.json"

    def post(url):
        raise PV.Stop("HTTP 404")
    with pytest.raises(PV.Stop):
        PV.swap(_s1(), champion=ch, url="u", post=post)
    assert not ch.exists()


def test_unconfirmed_reload_restores_previous_champion(tmp_path):
    ch = tmp_path / "champion.json"
    ch.write_text('{"id": "v1"}')
    n = []

    def post(url):
        n.append(1)
        return {"ok": True, "voice_id": "v1"} if len(n) == 1 else {"ok": False, "error": "load"}
    with pytest.raises(PV.Stop):
        PV.swap(_s1(), champion=ch, url="u", post=post)
    assert json.loads(ch.read_text()) == {"id": "v1"}
