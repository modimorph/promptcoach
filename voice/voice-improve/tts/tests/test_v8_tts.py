import json

import numpy as np
import pytest

from eval import gate as G
from tts import audio as A, cutter, cycle, scorer, speaker, synth

SR = A.SR


def speechy(seconds=40.0, seed=0, noise=0.0003, pause=0.5, burst=1.5, amp=0.3, f0=140):
    r = np.random.default_rng(seed)
    out, t = [], np.arange(int(burst * SR)) / SR
    while sum(len(o) for o in out) < seconds * SR:
        b = amp * np.sin(2 * np.pi * f0 * t) * np.hanning(len(t))
        out.append(b + noise * r.standard_normal(len(t)))
        out.append(noise * r.standard_normal(int(pause * SR)))
    return np.concatenate(out)[: int(seconds * SR)].astype(np.float32)


def test_snr_clipping_and_pauses():
    clean, noisy = speechy(20), speechy(20, noise=0.05)
    assert A.snr_db(clean) >= 20 > A.snr_db(noisy)
    assert not A.clipping(clean)
    hot = clean.copy()
    hot[1000:1005] = 1.0
    assert A.clipping(hot)
    assert len(A.pause_points(clean)) >= 10


def test_windows_are_10_to_25_s_and_pause_bounded():
    x = speechy(70)
    w = cutter.windows(x)
    assert w and all(10 <= (b - a) / SR <= 25 for a, b in w)
    pts = set(A.pause_points(x)) | {0, len(x)}
    assert all(b in pts for a, b in w)


def test_cut_session_filters_clipping_snr_and_heldout_overlap():
    st = {}
    assert cutter.cut_session("s-a", speechy(40), stats=st), st
    assert cutter.cut_session("s-noisy", speechy(40, noise=0.05), stats={}) == []
    hot = speechy(40)
    hot[::SR // 2] = 1.0
    hot[1::SR // 2] = 1.0
    hot[2::SR // 2] = 1.0
    assert cutter.cut_session("s-hot", hot, stats={}) == []
    x = speechy(40)
    kept = cutter.cut_session("s-b", x, overlaps=[(0.0, 40.0)], stats=st)
    assert kept == [] and st["dropped_heldout_overlap"] >= 1


def test_find_overlaps_sees_a_heldout_clip_inside_a_session():
    r = np.random.default_rng(3)
    x = (0.1 * r.standard_normal(30 * SR)).astype(np.float32)
    clip = x[8 * SR:13 * SR].copy()
    hits, best = cutter.find_overlaps(x, [clip, (0.1 * r.standard_normal(5 * SR)).astype(np.float32)])
    assert best > 0.9 and len(hits) == 1 and hits[0][0] < 8 and hits[0][1] > 13


def _fake_day0(tmp_path, with_clip_inside=True):
    import soundfile as sf
    d = tmp_path / "day0"
    (d / "sessions").mkdir(parents=True)
    (d / "clips").mkdir()
    sets = tmp_path / "sets"
    sets.mkdir()
    s_a = speechy(40, seed=1)
    sf.write(d / "sessions" / "s-a.flac", s_a, SR)
    sf.write(d / "sessions" / "s-siri.flac", speechy(40, seed=2), SR)
    sf.write(d / "clips" / "c-1.flac", s_a[5 * SR:12 * SR] if with_clip_inside else speechy(7, seed=9), SR)
    (sets / "day0_audio.json").write_text(json.dumps({"gate_clips": ["c-1"], "locked_clips": [],
                                                      "sessions": [{"id": "s-a"}, {"id": "s-siri", "siri_selftest": True}]}))
    return d, sets


def test_cut_all_skips_siri_and_never_cuts_over_a_heldout_clip(tmp_path):
    d, sets = _fake_day0(tmp_path)
    st = {}
    out = cutter.cut_all(d, sets, st)
    assert st["sessions_siri_skipped"] == 1 and st["sessions"] == 1 and st["heldout_ids"] == 1
    assert all(not (c.t0 < 13 and c.t1 > 4) for c in out)
    assert st["dropped_heldout_overlap"] >= 1


def test_cut_all_refuses_without_heldout_audio(tmp_path):
    d, sets = _fake_day0(tmp_path)
    (d / "clips" / "c-1.flac").unlink()
    with pytest.raises(FileNotFoundError):
        cutter.cut_all(d, sets, {})


def test_size_rule_stops_over_1gb_and_unknown():
    assert speaker.check_size("r", size_fn=lambda r: 380_000_000) == 380_000_000
    with pytest.raises(speaker.TooBig):
        speaker.check_size("r", size_fn=lambda r: 1_000_000_001)
    with pytest.raises(speaker.Unavailable):
        speaker.check_size("r", size_fn=lambda r: None)
    assert speaker.check_size("r", size_fn=lambda r: None, cached=True) == 0


def test_scorer_never_falls_back_over_a_too_big_model(monkeypatch):
    def boom(*a, **k):
        raise speaker.TooBig("x")
    monkeypatch.setattr(speaker, "WavLMEmbedder", boom)
    with pytest.raises(speaker.TooBig):
        speaker.scorer("wavlm", allow_smoke=True)


def test_scorer_without_models_needs_smoke_flag(monkeypatch):
    def nope(*a, **k):
        raise speaker.Unavailable("x")
    monkeypatch.setattr(speaker, "WavLMEmbedder", nope)
    monkeypatch.setattr(speaker, "SpeechbrainEmbedder", nope)
    with pytest.raises(speaker.Unavailable):
        speaker.scorer("wavlm")
    assert speaker.scorer("wavlm", allow_smoke=True).name == "mfcc"


def test_wer():
    c = scorer.wer_counts(["Hello, world!", "one two three"], ["hello world", "one three"])
    assert c == [(0, 2), (1, 3)] and scorer.corpus_wer(c) == pytest.approx(0.2)
    assert scorer.corpus_wer([]) is None


class Fake:
    name = "fake"

    def embed(self, wav):
        w = np.asarray(wav, dtype=np.float64)
        n = len(w) // 4
        return speaker._unit([abs(w[:n]).mean() + 1e-3, abs(w[n:2 * n]).mean() + 2e-3, abs(w[2 * n:]).mean() + 3e-3, w.std()])


def _cands():
    out = []
    for i, s in enumerate(["s-1", "s-1", "s-2", "s-3", "s-4"]):
        w = speechy(12, seed=i, amp=0.2 + 0.05 * i)
        out.append(cutter.Candidate(f"{s}@{i}", s, 0.0, 12.0, 30.0 - i, w))
    return out


def test_selector_ranks_best_first_and_is_stable():
    c = _cands()
    r1, r2 = cycle.rank_by_selector(c, Fake()), cycle.rank_by_selector(list(reversed(c)), Fake())
    assert [x.id for x, _ in r1] == [x.id for x, _ in r2]
    assert [s for _, s in r1] == sorted((s for _, s in r1), reverse=True)


def test_t0_is_seeded_distinct_and_capped():
    c = _cands()
    a, b = cycle.t0_pick(c, 3, 20261125), cycle.t0_pick(c, 3, 20261125)
    assert [x.id for x in a] == [x.id for x in b] and len({x.id for x in a}) == 3
    assert len(cycle.t0_pick(c, 10, 1)) == 5


def test_score_voice_numbers_and_bootstrap():
    texts = ["a b c", "d e f"]
    syn = synth.RefSynth()
    gate = {f"g{i}": Fake().embed(speechy(8, seed=10 + i)) for i in range(10)}
    st = syn.voice_state(speechy(12, seed=5), "x")
    s = scorer.score_voice(scorer.synth_audio(syn, st, texts), texts, gate, Fake(), asr=lambda w, sr: "a b c")
    assert len(s["sim2_clips"]) == 10 and -1 <= s["sim2_mean"] <= 1 and s["first_audio_p90_ms"] is None
    assert 0 < s["tts_wer"] < 1
    p = {"resamples": 500, "seed": 1, "alpha": 0.05}
    bb = scorer.paired_bootstrap(s["sim2_clips"], {k: v + 0.1 for k, v in s["sim2_clips"].items()}, p)
    assert bb["n"] == 10 and bb["lo"] == pytest.approx(0.1, abs=1e-5)


def _scores(delta=0.0, wer=0.05, p90=100.0):
    return {"sim2_clips": {f"g{i}": 0.6 + 0.01 * i + delta for i in range(10)}, "sim2_mean": 0.645 + delta, "tts_wer": wer,
            "first_audio_p90_ms": p90}


def test_gate_decide_hand_off_rejects_without_picks_and_promotes_with_them():
    proto = G.load_protocol()
    keep = ("sim2_clips", "sim2_mean", "tts_wer", "first_audio_p90_ms")
    champ, chall = _scores(), _scores(delta=0.03)
    r = G.decide("tts", champ, chall, {"gaps": {"pick_rate": 0.0}}, protocol=proto)
    assert r["decision"] == "reject" and "primary:pick_rate" in r["failing"]
    r = G.decide("tts", champ, {**chall, "picks": {"k": 8, "n": 10}}, {"gaps": {"pick_rate": 0.0}}, protocol=proto)
    assert r["decision"] == "promote", r["failing"]
    r = G.decide("tts", champ, {**chall, "tts_wer": None}, None, protocol=proto)
    assert r["decision"] == "reject" and "veto:tts_wer" in r["failing"]
    assert set(keep) <= set(chall)


def test_champion_loader(tmp_path):
    assert cycle.load_champion(tmp_path / "none.json") is None
    p = tmp_path / "champion.json"
    p.write_text(json.dumps({"voice_id": "v", "scores": _scores()}))
    assert cycle.load_champion(p)["voice_id"] == "v"
    p.write_text("not json")
    assert cycle.load_champion(p) is None


def test_decision_file_is_atomic_and_cycle_never_writes_champion(tmp_path):
    out = {"date": "20261125", "decision": "reject"}
    p = cycle.write_decision(out, tmp_path / "x" / "20261125-tts.json")
    assert json.loads(p.read_text()) == out and not list(p.parent.glob("*.tmp"))
    import ast
    tree = ast.parse((cycle.ROOT / "tts" / "cycle.py").read_text())
    calls = {n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
             for n in ast.walk(tree) if isinstance(n, ast.Call)}
    assert not calls & {"urlopen", "post", "request", "system", "Popen"}
    writes = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "write_text"]
    assert len(writes) == 1
