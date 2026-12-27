import os
import random
import shutil

import pytest

from eval import gate as G

PROTO = G.load_protocol()


def rw_inputs():
    champ = {"guard_fail_rate": 0.05, "fidelity_violation_rate": 0.04, "replay_guard_fail_rate": 0.06,
             "replay_fidelity_violation_rate": 0.05}
    chall = {"guard_fail_rate": 0.04, "fidelity_violation_rate": 0.04, "replay_guard_fail_rate": 0.05,
             "replay_fidelity_violation_rate": 0.05, "formal_words": 0, "compute_p90_ms": 240, "coach_gate_pass": True,
             "judge_meaning_kept": 0.98, "ab": {"human": [1.0] * 26 + [0.0] * 4}}
    return champ, chall, {"gaps": {"guard_fail_rate": 0.01}}


def asr_inputs():
    rng = random.Random(5)
    cu, hu = [], []
    for s in range(10):
        for j in range(12):
            n = rng.randint(8, 15)
            e = rng.randint(1, 3)
            cu.append({"id": f"s{s}u{j}", "session": f"s{s}", "edits": e, "n_ref": n})
            hu.append({"id": f"s{s}u{j}", "session": f"s{s}", "edits": max(0, e - 1), "n_ref": n})
    base = {"wer_noreg_earnings22": 0.12, "wer_noreg_voxpopuli": 0.09, "wer_dictation_gold": 0.05, "rtf": 0.10}
    chall = {**base, "wer_noreg_earnings22": 0.123, "rtf": 0.105, "utts": hu}
    return {**base, "utts": cu}, chall, {"gaps": {"wer_rel": 0.03}}


def tts_inputs():
    clips = {f"c{i}": 0.60 + 0.01 * (i % 3) for i in range(10)}
    champ = {"sim2_clips": clips, "sim2_mean": 0.61, "tts_wer": 0.06, "first_audio_p90_ms": 120}
    chall = {"sim2_clips": {k: v + 0.02 for k, v in clips.items()}, "sim2_mean": 0.63, "tts_wer": 0.05,
             "first_audio_p90_ms": 125, "picks": {"k": 8, "n": 10}}
    return champ, chall, {"gaps": {"sim2_mean": 0.01}}


INPUTS = {"rewriter": rw_inputs, "asr": asr_inputs, "tts": tts_inputs}


def test_real_protocol_loads_and_hash_matches():
    assert PROTO["_sha256"] == open(G.PROTOCOL_SHA_PATH).read().split()[0]
    assert PROTO["bootstrap"]["resamples"] == 4000 and PROTO["bootstrap"]["block"] == "session_id"


def test_protocol_hash_mismatch_refuses(tmp_path):
    p, h = tmp_path / "protocol.toml", tmp_path / "protocol.sha256"
    shutil.copy(G.PROTOCOL_PATH, p)
    shutil.copy(G.PROTOCOL_SHA_PATH, h)
    assert G.load_protocol(p, h)["_sha256"] == PROTO["_sha256"]
    p.write_text(p.read_text().replace("resamples = 4000", "resamples = 400"))
    with pytest.raises(G.ProtocolHashError):
        G.load_protocol(p, h)
    h.unlink()
    with pytest.raises(G.ProtocolHashError):
        G.load_protocol(p, h)


def test_decide_refuses_unhashed_protocol_dict():
    champ, chall, aa = rw_inputs()
    with pytest.raises(G.ProtocolHashError):
        G.decide("rewriter", champ, chall, aa, protocol={k: v for k, v in PROTO.items() if k != "_sha256"})


@pytest.mark.parametrize("model", ["rewriter", "asr", "tts"])
def test_good_challenger_promotes(model):
    champ, chall, aa = INPUTS[model]()
    r = G.decide(model, champ, chall, aa, protocol=PROTO)
    assert r["decision"] == "promote", r["failing"]
    assert r["protocol_sha256"] == PROTO["_sha256"]


@pytest.mark.parametrize("model,key,bad", [
    ("rewriter", "guard_fail_rate", 0.06),
    ("rewriter", "formal_words", 1),
    ("rewriter", "compute_p90_ms", 261),
    ("rewriter", "judge_meaning_kept", 0.96),
    ("rewriter", "coach_gate_pass", False),
    ("asr", "wer_noreg_voxpopuli", 0.096),
    ("asr", "rtf", 0.111),
    ("tts", "tts_wer", 0.07),
    ("tts", "first_audio_p90_ms", 131),
])
def test_veto_rejects_although_primary_passes(model, key, bad):
    champ, chall, aa = INPUTS[model]()
    chall[key] = bad
    r = G.decide(model, champ, chall, aa, protocol=PROTO)
    assert r["numbers"]["primary"]["ok"] is True
    assert r["decision"] == "reject"
    assert any(f.startswith("veto:") for f in r["failing"]), r["failing"]


def test_missing_veto_input_rejects():
    champ, chall, aa = rw_inputs()
    del chall["compute_p90_ms"]
    r = G.decide("rewriter", champ, chall, aa, protocol=PROTO)
    assert r["decision"] == "reject" and "veto:compute_p90_ms" in r["failing"]


def test_tts_latinx_and_sim2_vetoes():
    champ, chall, aa = tts_inputs()
    chall["sim2_mean"] = 0.45
    assert "veto:latinx" in G.decide("tts", champ, chall, aa, protocol=PROTO)["failing"]
    champ, chall, aa = tts_inputs()
    chall["sim2_clips"] = {k: v - 0.05 for k, v in champ["sim2_clips"].items()}
    assert "veto:sim2_not_lower" in G.decide("tts", champ, chall, aa, protocol=PROTO)["failing"]
    champ, chall, aa = tts_inputs()
    chall["sim2_clips"] = dict(list(chall["sim2_clips"].items())[:9])
    assert "veto:sim2_not_lower" in G.decide("tts", champ, chall, aa, protocol=PROTO)["failing"]


def test_aa_missing_rejects_every_model():
    for model, f in INPUTS.items():
        champ, chall, _ = f()
        r = G.decide(model, champ, chall, None, protocol=PROTO)
        assert r["decision"] == "reject" and "aa_missing" in r["failing"]


def test_asr_gain_below_mde_rejects():
    champ, chall, _ = asr_inputs()
    r = G.decide("asr", champ, chall, {"gaps": {"wer_rel": 0.9}}, protocol=PROTO)
    p = r["numbers"]["primary"]
    assert p["hi"] < 0 and p["gain"] < p["mde"] == 0.9
    assert r["decision"] == "reject" and "primary:wer_rel" in r["failing"]
    r = G.decide("asr", champ, chall, {"gaps": {"other": 0.01}}, protocol=PROTO)
    assert "primary:wer_rel" in r["failing"]


def test_asr_needs_sessions_and_matching_ids():
    champ, chall, aa = asr_inputs()
    one = [dict(u, session="s0") for u in champ["utts"]]
    r = G.decide("asr", {**champ, "utts": one}, {**chall, "utts": [dict(u, session="s0") for u in chall["utts"]]}, aa,
                 protocol=PROTO)
    assert "primary:wer_rel" in r["failing"]
    r = G.decide("asr", champ, {**chall, "utts": chall["utts"][1:]}, aa, protocol=PROTO)
    assert "primary:wer_rel" in r["failing"]


def test_rewriter_primary_rules():
    champ, chall, aa = rw_inputs()
    chall["ab"] = {"human": [1.0] * 20}
    assert "primary:ab_winrate" in G.decide("rewriter", champ, chall, aa, protocol=PROTO)["failing"]
    chall["ab"] = {"human": [1.0] * 17 + [0.0] * 13}
    assert "primary:ab_winrate" in G.decide("rewriter", champ, chall, aa, protocol=PROTO)["failing"]


def test_tts_primary_rules_nightly_and_final():
    champ, chall, aa = tts_inputs()
    chall["picks"] = {"k": 6, "n": 10}
    assert "primary:pick_rate" in G.decide("tts", champ, chall, aa, protocol=PROTO)["failing"]
    chall["picks"] = {"k": 7, "n": 10}
    assert G.decide("tts", champ, chall, aa, protocol=PROTO)["decision"] == "promote"
    chall["picks"] = {"k": 14, "n": 20}
    assert "primary:pick_rate" in G.decide("tts", champ, chall, aa, protocol=PROTO, stage="final")["failing"]
    chall["picks"] = {"k": 15, "n": 20}
    assert G.decide("tts", champ, chall, aa, protocol=PROTO, stage="final")["decision"] == "promote"


def test_refuse_locked_paths():
    locked = G.LOCKED_DIRS[0]
    for p in (locked, locked / "MANIFEST.json", G.EVAL_DIR / "sets" / ".." / "locked" / "x.json"):
        with pytest.raises(G.LockedAccessError):
            G.refuse_locked(p)
    assert G.refuse_locked(G.EVAL_DIR / "sets" / "x.json")
    assert G.refuse_locked(G.EVAL_DIR / "locked_used.json")


def test_gate_code_cannot_open_locked(tmp_path, monkeypatch):
    locked = tmp_path / "locked"
    locked.mkdir()
    (locked / "MANIFEST.json").write_text("{}")
    os.symlink(locked, tmp_path / "alias")
    monkeypatch.setattr(G, "LOCKED_DIRS", [locked])
    with G.locked_guard():
        for attempt in (lambda: open(locked / "MANIFEST.json"), lambda: os.listdir(locked),
                        lambda: (tmp_path / "alias" / "MANIFEST.json").read_text(),
                        lambda: os.scandir(locked)):
            with pytest.raises(G.LockedAccessError):
                attempt()
    assert open(locked / "MANIFEST.json").read() == "{}"

    def sneaky(*a, **k):
        open(locked / "MANIFEST.json").read()
    monkeypatch.setitem(G._PRIMARY, "rewriter", sneaky)
    champ, chall, aa = rw_inputs()
    with pytest.raises(G.LockedAccessError):
        G.decide("rewriter", champ, chall, aa, protocol=PROTO)


def test_real_locked_dir_is_guarded_without_touching_it():
    with G.locked_guard():
        with pytest.raises(G.LockedAccessError):
            open(G.EVAL_DIR / "locked" / "v1-test-never-created.json")


def test_rollback_triggers():
    rb = lambda **k: G.rollback_check({"n_utts": 100, "fallback_rate_excl_filler": 0.10, "server_p90_ms": 250,
                                       "error_times": [], **k}, day0_fallback_rate=0.08, protocol=PROTO)
    assert rb()["rollback"] is False
    assert rb(fallback_rate_excl_filler=0.14)["rollback"] is True
    assert rb(server_p90_ms=301)["rollback"] is True
    assert rb(n_utts=40, server_p90_ms=900)["rollback"] is False
    assert rb(n_utts=5, error_times=[0, 30, 59])["rollback"] is True
    assert rb(n_utts=5, error_times=[0, 30, 61])["rollback"] is False


def test_y8_rule():
    apple = {"counts": [(3, 100)] * 10, "lags_ms": [1000] * 10}
    ok = {"counts": [(3, 100)] * 9 + [(4, 100)], "lags_ms": [1090] * 10}
    assert G.y8_decide(apple, ok, protocol=PROTO)["pass"] is True
    slow = {"counts": [(3, 100)] * 10, "lags_ms": [2060] * 10}
    r = G.y8_decide(apple, slow, protocol=PROTO)
    assert r["pass"] is False and r["rules"]["median_lag"] is False
    assert G.y8_decide({"counts": [(3, 100)] * 9, "lags_ms": [1] * 9}, slow, protocol=PROTO)["pass"] is False
