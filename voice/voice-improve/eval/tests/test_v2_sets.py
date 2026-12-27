import json
import sys
from pathlib import Path

import pytest

EVAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EVAL))
import build_sets as B  # noqa: E402

SALT = "unit-test-salt"
IDS = [f"item-{i:03d}" for i in range(175)]


def test_split_lowest_is_deterministic_and_exact():
    a1, g1 = B.split_lowest(IDS, SALT, 60)
    a2, g2 = B.split_lowest(list(reversed(IDS)), SALT, 60)
    assert (a1, g1) == (a2, g2)
    assert len(a1) == 60 and len(g1) == 115 and not set(a1) & set(g1) and set(a1) | set(g1) == set(IDS)
    b = [B.hash_bucket(i, SALT) for i in a1]
    assert max(b) <= min(B.hash_bucket(i, SALT) for i in g1)


def test_split_by_session_never_splits_a_session():
    items = [{"id": f"i{n}", "session": f"s{n % 13}"} for n in range(175)]
    a, g = B.split_by_session(items, SALT, 60)
    assert len(a) <= 60 and len(a) + len(g) == 175 and not set(a) & set(g)
    sess = {x["id"]: x["session"] for x in items}
    assert not {sess[i] for i in a} & {sess[i] for i in g}
    assert (a, g) == B.split_by_session(list(reversed(items)), SALT, 60)
    assert B.split_by_session(items, SALT + "x", 60)[0] != a


def test_split_changes_with_salt():
    a1, _ = B.split_lowest(IDS, SALT, 60)
    a2, _ = B.split_lowest(IDS, SALT + "x", 60)
    assert a1 != a2


def test_split_below():
    lk, gt = B.split_below(IDS, SALT, 0.30)
    assert not set(lk) & set(gt) and set(lk) | set(gt) == set(IDS)
    assert all(B.hash_bucket(i, SALT) < 0.30 for i in lk)


def test_bucket_matches_v1_stats():
    stats = pytest.importorskip("stats") if False else None
    p = EVAL / "stats.py"
    if not p.exists():
        pytest.skip("V1 stats.py missing")
    import importlib.util
    spec = importlib.util.spec_from_file_location("v1_stats", p)
    m = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(m)
    except Exception as e:
        pytest.skip(f"V1 stats not importable: {e!r}")
    for i in IDS[:20]:
        assert m.hash_bucket(i, SALT) == B.hash_bucket(i, SALT)


def test_pick_clips_caps_per_source():
    cands = [{"id": f"c{i}", "src": "A" if i < 8 else f"S{i}"} for i in range(20)]
    out = B.pick_clips(cands, SALT, 10, {"A": 2})
    assert len(out) == 10 and sum(c["src"] == "A" for c in out) <= 2


def test_segment_speech_cuts_at_pauses():
    fs = 0.02
    speech = [-20.0] * 350
    pause = [-60.0] * 25
    quiet = [-60.0] * 800
    segs = B.segment_speech(quiet + [-60.0] + speech + pause + speech + pause + speech, fs, 5.0, 10.0)
    assert len(segs) >= 1 and all(5.0 <= b - a <= 10.0 for a, b in segs)


def test_split_by_session_bucket():
    items = [{"id": f"i{n}", "session": f"s{n % 13}"} for n in range(175)]
    a, g = B.split_by_session_bucket(items, SALT, 0.34)
    sess = {x["id"]: x["session"] for x in items}
    assert len(a) + len(g) == 175 and not {sess[i] for i in a} & {sess[i] for i in g}
    assert (a, g) == B.split_by_session_bucket(list(reversed(items)), SALT, 0.34)


def test_rw_locked_not_in_gate_on_real_files():
    gate_p = EVAL / "sets" / "rw_gate.json"
    man_p = EVAL / "locked" / "MANIFEST.json"
    if not gate_p.exists() or not man_p.exists():
        pytest.skip("sets not built")
    gate = {x["id"] for x in json.loads(gate_p.read_text())["items"]}
    man = json.loads(man_p.read_text())
    assert not gate & set(man["sets"]["l_rw"]["ids"])
    assert len(gate) + man["sets"]["l_rw"]["n"] == 175 and man["sets"]["l_rw"]["n"] == 81
    src = {json.loads(l)["id"]: json.loads(l)["session"] for l in (EVAL / "locked/content/l_rw.jsonl").read_text().splitlines()}
    gsess = {x["session"] for x in json.loads(gate_p.read_text())["items"]}
    assert not set(src.values()) & gsess
    assert len(set(src.values())) >= 5 and len(gsess) >= 5
    tg = json.loads((EVAL / "sets" / "tts_gate.json").read_text())
    assert not {c["id"] for c in tg["clips"]} & set(man["sets"]["l_tts_clips"]["ids"])
    assert not {t["text"] for t in tg["texts"]} & {json.loads(l)["text"] for l in (EVAL / "locked/content/l_tts_texts.jsonl").read_text().splitlines()}
    assert all(c["dur"] >= 5.0 for c in tg["clips"])
    assert all(m["dur"] >= 5.0 for m in man["sets"]["l_tts_clips"]["meta"].values())


def test_manifest_and_sets_hashes_verify():
    if not (EVAL / "locked" / "MANIFEST.json").exists():
        pytest.skip("sets not built")
    assert B.cmd_verify(None) == 0


def test_manifest_has_ids_and_hashes_only():
    man = json.loads((EVAL / "locked" / "MANIFEST.json").read_text())
    blob = json.dumps(man)
    rw = [json.loads(l) for l in (EVAL / "locked/content/l_rw.jsonl").read_text().splitlines()]
    for r in rw[:10]:
        assert r["raw"] not in blob
