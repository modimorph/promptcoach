import datetime as dt
import hashlib
import json
import random
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from synth import asr_gen, batch, common as C, dual_filter as DF, pool as P, rw_gen   # noqa: E402

SR = 16000


class FakeEngine(asr_gen.Engine):
    def __init__(self, name, gpu=False):
        self.name, self.gpu, self.voice_state_id = name, gpu, "vs-test"

    def synth(self, text):
        t = np.arange(int(0.5 * 24000)) / 24000
        return (0.3 * np.sin(2 * np.pi * 200 * t)).astype(np.float32), 24000


TEXTS = [{"utt_id": f"u{i}", "text": f"please send the report number {i} today", "kind": "verified"} for i in range(8)]


def mkpool(tmp_path):
    return P.Pool(tmp_path / "pool", sets_dir=tmp_path / "nosets")


def test_select_texts_only_verified_or_voted():
    rows = [{"utt_id": "a", "text": "x y", "kind": "verified"},
            {"utt_id": "b", "text": "x y", "kind": "pseudo", "vote_passed": True},
            {"utt_id": "c", "text": "x y", "kind": "pseudo", "vote_passed": False},
            {"utt_id": "d", "text": "x y", "kind": "pseudo"},
            {"utt_id": "e", "text": "x y", "kind": "model"},
            {"utt_id": "f", "text": "x y", "kind": "teacher"},
            {"utt_id": "a", "text": "again", "kind": "verified"}]
    keep, c = asr_gen.select_texts(rows)
    assert [k["utt_id"] for k in keep] == ["a", "b"]
    assert c["drop_unvoted"] == 2 and c["drop_kind"] == 2


def test_jitter_within_bounds_and_default_source():
    b = C.load_jitter()
    rng = random.Random(1)
    for _ in range(200):
        j = asr_gen.jitter(rng, b)
        assert b["speed_min"] <= j["speed"] <= b["speed_max"] and b["gain_db_min"] <= j["gain_db"] <= b["gain_db_max"]
    assert b["source"] in ("default", "arms.toml")


def test_load_jitter_reads_arms_toml(tmp_path):
    f = tmp_path / "a.toml"
    f.write_text("[synth.jitter]\nspeed_min=0.97\nspeed_max=1.03\n")
    b = C.load_jitter(f)
    assert b["speed_min"] == 0.97 and b["source"] == "arms.toml" and b["gain_db_max"] == 3.0


def test_render_batch_records_and_flac(tmp_path):
    import soundfile as sf
    recs, c = asr_gen.render_batch(TEXTS, FakeEngine("pocket"), tmp_path, 5, now=dt.datetime(2026, 11, 27, 10, 0))
    assert c["rendered"] == 5 and len(recs) == 5
    for r in recs:
        assert r["synthetic"] is True and r["engine"] == "pocket" and r["voice_state_id"] == "vs-test"
        assert r["source_id"].startswith("u") and "text" not in r
        info = sf.info(r["path"])
        assert info.samplerate == SR and info.channels == 1 and info.format == "FLAC"
        assert hashlib.sha256(Path(r["path"]).read_bytes()).hexdigest() == r["sha256"]


def test_gpu_engine_only_in_18_slot_and_not_beside_a_job(tmp_path):
    e = FakeEngine("voxcpm2", gpu=True)
    for now, busy in [(dt.datetime(2026, 11, 27, 15, 0), False), (dt.datetime(2026, 11, 27, 19, 0), False),
                      (dt.datetime(2026, 11, 27, 18, 30), True)]:
        with pytest.raises(asr_gen.GpuSlotError):
            asr_gen.render_batch(TEXTS, e, tmp_path, 2, now=now, gpu_busy=busy)
    recs, _ = asr_gen.render_batch(TEXTS, e, tmp_path, 2, now=dt.datetime(2026, 11, 27, 18, 30))
    assert len(recs) == 2


def test_apply_jitter_no_clipping():
    x = np.full(1600, 0.9, np.float32)
    y = asr_gen.apply_jitter(x, SR, {"speed": 1.05, "gain_db": 6.0})
    assert float(np.max(np.abs(y))) <= 0.99 + 1e-6


def test_dual_filter_bound_and_counts(tmp_path):
    clips = [{"id": f"c{i}", "source_id": "u0", "engine": "pocket" if i < 3 else "voxcpm2", "path": str(i)} for i in range(6)]
    src = {"u0": "send the report today"}
    a = {"0": "send the report today", "1": "send the report today", "2": "send a report today",
         "3": "send the report today", "4": "totally different words here now", "5": "send the report today"}
    b = {**a, "3": "send the report today", "5": "send report"}
    sc = DF.score_clips(clips, src, a.__getitem__, b.__getitem__)
    out, counts = DF.apply_bound(sc, 0.3)
    v = {o["id"]: o["verdict"] for o in out}
    assert v["c0"] == v["c1"] == v["c2"] == v["c3"] == "keep" and v["c4"] == "drop" and v["c5"] == "drop"
    assert counts == {"pocket": {"keep": 3, "drop": 0}, "voxcpm2": {"keep": 1, "drop": 2}}
    fb = DF.freeze_bound(sc)
    assert 0 <= fb["bound_wer"] <= DF.BOUND_CAP and fb["n"] == 6


def test_wer_basic():
    assert C.wer("The cat, sat.", "the cat sat") == 0.0
    assert C.wer("a b c d", "a b c") == 0.25


def ok_scorer(src, out):
    return {"guard_fail": False, "viol": [], "edit": 0.2}


def test_perturb_never_drops_words():
    rng = random.Random(0)
    base = "I want to write the report and then send it to their team before four today"
    for i in range(500):
        v = rw_gen.perturb(base, rng, rng.choice([1, 2, 3, 4]))
        assert rw_gen.no_word_dropped(base, v), v


def test_no_word_dropped_detects_drops():
    assert not rw_gen.no_word_dropped("a b c d", "a b d")
    assert not rw_gen.no_word_dropped("a b c d", "a x d")
    assert rw_gen.no_word_dropped("a b c", "a um b b c")


def test_make_variant_one_per_real_and_tagged():
    real = {"id": "r1", "input": "so I think we should send the report", "target": "we should send the report"}
    row, why = rw_gen.make_variant(real, random.Random(2), scorer=ok_scorer)
    assert row and row["synthetic"] is True and row["source_id"] == "r1" and row["target"] == real["target"]
    assert rw_gen.no_word_dropped(real["input"], row["input"])


def test_make_variant_rejects_on_fidelity_guard_band():
    real = {"id": "r1", "input": "send the report", "target": "send the report"}
    for sc, reason in [(lambda s, o: {"guard_fail": False, "viol": ["x"], "edit": 0.2}, "fidelity"),
                       (lambda s, o: {"guard_fail": True, "viol": [], "edit": 0.2}, "guard"),
                       (lambda s, o: {"guard_fail": False, "viol": [], "edit": 0.9}, "band"),
                       (lambda s, o: {"guard_fail": False, "viol": [], "edit": 0.0}, "band")]:
        row, why = rw_gen.make_variant(real, random.Random(3), scorer=sc)
        assert row is None and why == reason


def test_paraphrase_that_drops_words_is_refused():
    real = {"id": "r1", "input": "please send the report today", "target": "send the report today"}
    calls = []

    def para(t, temp):
        calls.append(temp)
        return "send report"
    rows, st = rw_gen.make_batch([real], paraphrase=para, scorer=lambda s, o: {"guard_fail": False, "viol": [], "edit": 0.2})
    assert calls and calls[0] > 0
    assert all(rw_gen.no_word_dropped(real["input"], r["input"]) for r in rows)


def test_real_grader_scores_a_filler_variant():
    real = {"id": "r1", "input": "we should send the report today", "target": "we should send the report today"}
    v = "we should um send the report today"
    ok, why, s = rw_gen.check_variant(v, real["target"], band=(0.0, 0.5))
    assert ok, (why, s)


def test_batch_stats_have_pass_rate():
    reals = [{"id": f"r{i}", "input": f"so I think we should send report number {i}", "target": f"we should send report number {i}"}
             for i in range(10)]
    rows, st = rw_gen.make_batch(reals, scorer=ok_scorer)
    assert st["n_real"] == 10 and 0 <= st["fidelity_pass_rate"] <= 1 and len({r["source_id"] for r in rows}) == len(rows)


def entry(i, **kw):
    return {"id": f"syn-{i}", "source_id": f"u{i}", "engine": "pocket", "date": "2026-11-27", "verdict": "keep",
            "sha256": "ab" * 32, "synthetic": True, "kind": "asr", **kw}


def test_pool_has_no_delete_or_regenerate():
    names = {n.lower() for n in dir(P.Pool) if not n.startswith("_")}
    for bad in ("delete", "remove", "regenerate", "clear", "drop", "update", "overwrite", "reset", "pop", "purge"):
        assert not any(bad in n for n in names), (bad, names)


def test_pool_add_accumulates_and_never_overwrites(tmp_path):
    p = mkpool(tmp_path)
    assert p.add(entry(1)) and not p.add(entry(1, engine="voxcpm2"))
    assert p.add(entry(2))
    assert [r["engine"] for r in p.entries()] == ["pocket", "pocket"]
    with pytest.raises(P.PoolError):
        p.add({k: v for k, v in entry(3).items() if k != "sha256"})
    with pytest.raises(P.PoolError):
        p.add(entry(4, synthetic=False))


def test_mix_share_and_pool_unchanged(tmp_path):
    p = mkpool(tmp_path)
    for i in range(30):
        p.add(entry(i, verdict="keep" if i % 5 else "drop"))
    before = p.index.read_bytes()
    real = [{"id": f"real{i}"} for i in range(8)]
    for share, nsyn in [(0.0, 0), (0.25, 3), (0.5, 8), (0.75, 24)]:
        m = p.mix(real, share, seed=1)
        assert m[:8] == real
        assert len(m) - 8 == nsyn or share == 0.75
        assert all(x.get("synthetic") for x in m[8:]) and all(x["verdict"] == "keep" for x in m[8:])
    assert p.index.read_bytes() == before
    assert p.mix(real, 0.5, seed=1) == p.mix(real, 0.5, seed=1)
    with pytest.raises(P.PoolError):
        p.mix(real, 1.0)


def test_mix_by_weight(tmp_path):
    p = mkpool(tmp_path)
    for i in range(10):
        p.add(entry(i, dur_s=2.0))
    real = [{"id": "r", "dur_s": 8.0}]
    m = p.mix(real, 0.5, weight=lambda x: x["dur_s"])
    assert sum(x["dur_s"] for x in m[1:]) >= 8.0 and len(m) == 5


def test_pool_refuses_ids_in_eval_sets(tmp_path):
    sets = tmp_path / "sets"
    sets.mkdir()
    (sets / "g.json").write_text(json.dumps({"items": [{"id": "evalA"}, {"utt_id": "evalB"}]}))
    lk = tmp_path / "locked_ids.txt"
    lk.write_text("lockedX\n")
    p = P.Pool(tmp_path / "pool", sets_dir=sets, locked_ids_file=str(lk))
    for bad in (entry(1, id="evalA"), entry(2, source_id="evalB"), entry(3, id="lockedX"), entry(4, source_id="lockedX")):
        with pytest.raises(P.PoolError):
            p.add(bad)
    assert p.add(entry(5))


def test_no_synthetic_id_in_eval_manifests():
    sets = ROOT / "eval" / "sets"
    ids = P.eval_ids(sets)
    assert ids, "eval/sets manifests gave no ids"
    assert not [i for i in ids if i.startswith("syn-")]
    flagged = []

    def walk(o):
        if isinstance(o, dict):
            if o.get("synthetic") is True:
                flagged.append(1)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    for f in sets.glob("*.json"):
        walk(json.loads(f.read_text(encoding="utf-8")))
    assert not flagged


def test_no_synthetic_id_in_eval_for_pool_entries(tmp_path):
    p = P.Pool(C.ROOT / "synth" / "data" / "pool")
    ev = P.eval_ids(P.SETS_DIR)
    for r in p.entries():
        assert r["id"] not in ev and r["source_id"] not in ev and r["synthetic"] is True


def test_asr_batch_first_batch_freezes_bound_and_one_lineage_line(tmp_path, monkeypatch):
    monkeypatch.setenv("SYNTH_DATA", str(tmp_path / "data"))
    src = {t["utt_id"]: t["text"] for t in TEXTS}
    seen = {}

    def asr(path):
        return "send the report"

    p = mkpool(tmp_path)
    res = batch.asr_batch("b1", TEXTS, [FakeEngine("pocket"), FakeEngine("voxcpm2", gpu=True)], asr, asr, tmp_path / "clips", p,
                          n_per_engine=4, now=dt.datetime(2026, 11, 27, 18, 5))
    assert res["bound_frozen_now"] is not None and res["bound"] <= DF.BOUND_CAP
    assert set(res["keep_drop"]) == {"pocket", "voxcpm2"}
    lines = (tmp_path / "data" / "lineage.jsonl").read_text().splitlines()
    assert len(lines) == 1 and json.loads(lines[0])["batch"] == "b1"
    assert res["pool"]["added"] == 8


def test_rw_batch_lineage_and_pool(tmp_path, monkeypatch):
    monkeypatch.setenv("SYNTH_DATA", str(tmp_path / "data"))
    reals = [{"id": f"r{i}", "input": f"so I think we should send report {i}", "target": f"we should send report {i}"} for i in range(6)]
    p = mkpool(tmp_path)
    res = batch.rw_batch("b2", reals, p, "2026-11-27", scorer=ok_scorer)
    assert res["pool"]["added"] == res["n_variants"] <= 6
    assert len((tmp_path / "data" / "lineage.jsonl").read_text().splitlines()) == 1
