import copy
import functools
import json
import os
import re
import sys
from pathlib import Path

import pytest

VI = Path(__file__).resolve().parent.parent
for p in (os.path.expanduser("~/cluster/prompt-coach/asr"), os.path.expanduser("~/cluster/prompt-coach/lab"), str(VI),
          str(VI / "asr")):
    if p not in sys.path:
        sys.path.insert(0, p)
from asrlab import nightly as N  # noqa: E402
from asrlab import train_lora as T  # noqa: E402
import dose as D  # noqa: E402
import y8 as Y  # noqa: E402
from eval import gate as G  # noqa: E402


def real(n=40, secs=20.0):
    return [{"key": f"r{i}", "audio": f"/x/r{i}.flac", "text": "a real sentence here", "secs": secs} for i in range(n)]


def pool(n=100, secs=10.0):
    return [{"key": f"p{i}", "audio": f"/p/p{i}.flac", "text": "public speech sentence", "secs": secs} for i in range(n)]


def test_targets_default_is_unchanged_and_encoder_option_adds_the_tower():
    assert T.TARGETS["decoder"] == T.TARGET_RE
    assert T.TARGET_RE == r".*language_model.*\.(q_proj|k_proj|v_proj|o_proj|gate_proj|up_proj|down_proj)$"
    enc = re.compile(T.TARGETS["encoder+decoder"])
    assert enc.fullmatch("model.audio_tower.layers.3.self_attn.q_proj")
    assert enc.fullmatch("model.audio_tower.layers.3.fc1")
    assert enc.fullmatch("model.language_model.layers.0.mlp.down_proj")
    assert not re.compile(T.TARGETS["decoder"]).fullmatch("model.audio_tower.layers.3.self_attn.q_proj")
    assert not enc.fullmatch("model.audio_tower.proj1")


def test_cli_targets_choices():
    import argparse
    src = Path(T.__file__).read_text()
    assert '"--targets", choices=sorted(TARGETS), default="decoder"' in src and argparse


def test_dose_subset_minutes_nested_and_inputs_untouched():
    rows = real(40, 20.0)
    before = copy.deepcopy(rows)
    d25, d50, d100 = (N.dose_subset(rows, p) for p in N.DOSES)
    assert sum(x["secs"] for x in d25) == pytest.approx(0.25 * 800, abs=20)
    assert sum(x["secs"] for x in d50) == pytest.approx(0.50 * 800, abs=20)
    assert len(d100) == 40
    k25, k50 = [x["key"] for x in d25], [x["key"] for x in d50]
    assert k50[: len(k25)] == k25
    assert rows == before
    with pytest.raises(ValueError):
        N.dose_subset(rows, 0)


def test_pooled_control_matches_minutes_or_refuses():
    got = N.pooled_control(pool(100, 10.0), minutes=8.0)
    assert sum(x["secs"] for x in got) / 60 == pytest.approx(8.0, abs=10 / 60 + 1e-9)
    assert N.pooled_control(pool(3, 10.0), minutes=8.0) == []
    assert N.pooled_control([{"key": "n", "audio": "a", "text": "t"}], minutes=0.1) == []


def test_arm_rows_a2_has_none_of_his_voice_and_matched_minutes():
    r = real(30, 20.0)
    rows, mix = N.arm_rows("A2", r, pool(200, 10.0), dose=100)
    assert all(x["key"].startswith("p") for x in rows)
    assert mix["pool_min_used"] == pytest.approx(10.0, abs=0.2) and mix["real_min_used"] == 0.0
    assert mix["synthetic_pct"] == 0 and mix["replay_pct"] == 0
    a3, mix3 = N.arm_rows("A3", r, [], dose=50)
    assert mix3["real_min_used"] == pytest.approx(5.0, abs=0.4) and mix3["dose_pct"] == 50
    assert all(x["key"].startswith("r") for x in a3)


def test_arm_spec_reads_target_from_arms_toml_only():
    assert N.arm_spec(VI, "A3")["target"] == "encoder+decoder"
    assert N.arm_spec(VI, "A1")["target"] == "decoder"
    assert N.arm_spec(VI, "A2")["target"] == "decoder"
    with pytest.raises(ValueError):
        N.arm_spec(VI, "R1")


def live_rows(n=45, secs=20.0):
    return [{"utt": f"u{i}", "src": "live", "asr": {"text": "this is a short test sentence", "audio_secs": secs},
             "day": "2026-11-26"} for i in range(n)]


@pytest.fixture
def env(tmp_path, monkeypatch):
    r = tmp_path / "coach"
    (r / "data").mkdir(parents=True)
    vi = tmp_path / "vi"
    (vi / "board").mkdir(parents=True)
    os.symlink(VI / "eval", vi / "eval")
    os.symlink(VI / "queue", vi / "queue")
    monkeypatch.setattr(N, "dictation_rows", lambda root: [])
    monkeypatch.setattr(N, "voice_manifest", lambda cr, chosen, out: [
        {"key": c["utt"], "audio": str(out / f"{c['utt']}.flac"), "text": c["text"], "secs": c["secs"]} for c in chosen])
    monkeypatch.setattr(N, "gate_items", lambda vi_, root: [])
    return r, vi, tmp_path


def test_a3_passes_encoder_decoder_to_the_trainer_and_logs_the_mix(env, monkeypatch):
    r, vi, tmp = env
    seen = {}

    def fake_run_trainer(man, steps, out, targets="decoder"):
        seen.update(targets=targets, rows=len(man.read_text().splitlines()))
        return {"steps": steps, "keys_ok": False}
    monkeypatch.setattr(N, "run_trainer", fake_run_trainer)
    rec = N.voice_cycle(r, vi, tmp, voice_source=lambda c: live_rows(), champion=dict, arm="A3", dose=50, day="2026-11-26")
    assert seen["targets"] == "encoder+decoder" and seen["rows"] == 23
    assert rec["data_mix"]["dose_pct"] == 50 and rec["data_mix"]["synthetic_pct"] == 0
    assert (vi / "state/decisions/20261126-asr-A3-d50.json").exists()
    assert not (vi / "state/decisions/20261126-asr.json").exists()


def test_a1_default_keeps_decoder_target_and_file_name(env, monkeypatch):
    r, vi, tmp = env
    seen = {}
    monkeypatch.setattr(N, "run_trainer", lambda man, steps, out, targets="decoder": seen.update(t=targets) or {"keys_ok": False})
    N.voice_cycle(r, vi, tmp, voice_source=lambda c: live_rows(), champion=dict, day="2026-11-26")
    assert seen["t"] == "decoder" and (vi / "state/decisions/20261126-asr.json").exists()


def test_c_pool_without_pool_audio_is_no_candidate_not_an_unmatched_run(env):
    r, vi, tmp = env
    called = []
    rec = N.voice_cycle(r, vi, tmp, voice_source=lambda c: live_rows(), champion=dict, arm="A2", dose=100,
                        pool_source=lambda: pool(3, 10.0), trainer=lambda *a: called.append(1), day="2026-11-26")
    assert rec["verdict"] == "no_candidate" and not called
    rec = N.voice_cycle(r, vi, tmp, voice_source=lambda c: live_rows(), champion=dict, arm="A2", dose=100,
                        pool_source=lambda: pool(300, 10.0), trainer=lambda m, s, o: {"keys_ok": False}, day="2026-11-27")
    assert rec["data_mix"]["pool_min_used"] == pytest.approx(15.0, abs=0.2) and rec["data_mix"]["real_min_used"] == 0.0


def scores(edits, sess=6):
    u = [{"id": f"i{k}", "session": f"s{k % sess}", "edits": e, "n_ref": 20} for k, e in enumerate(edits)]
    return {"utts": u, "wer_dictation_gold": sum(edits) / (20 * len(edits)), "wer_noreg_earnings22": 0.1, "wer_noreg_voxpopuli": 0.1}


def test_wer_row_has_a_block_bootstrap_ci_and_no_text():
    proto = G.load_protocol()
    row = D.rows_from_scores(scores([6] * 24), scores([3] * 24), proto)
    assert row["rel"] == pytest.approx(-0.5) and row["ci_lo"] <= row["rel"] <= row["ci_hi"] and row["n_blocks"] == 6
    assert D.rows_from_scores({"utts": []}, {"utts": []}, proto)["ci_lo"] is None
    out = D.table([{"arm": "A3", "dose_pct": 50, "verdict": "would_not", "data_mix": {"real_min_used": 7.5, "pool_min_used": 0.0},
                    "wer": row}])
    assert "A3" in out and "[" in out


def y8_inputs(wer_pc_extra=0, lag_pc=0.0, n=10):
    refs = {f"rec{i}": "one two three four five six seven eight nine ten" for i in range(n)}
    good = "one two three four five six seven eight nine ten"
    bad = "one two three four five six seven eight nine"
    res = {Y.BASE: {k: {"text": good, "lag_ms": 300.0 + i} for i, k in enumerate(refs)},
           Y.CAND: {k: {"text": bad if i < wer_pc_extra else good, "lag_ms": 300.0 + i + lag_pc} for i, k in enumerate(refs)}}
    return refs, res


def test_y8_pass_and_each_rule_line_can_fail():
    proto = G.load_protocol()
    refs, res = y8_inputs()
    t = Y.score(refs, res, proto)
    v = Y.verdict(t, proto)
    assert v["pass"] and [x["rule"] for x in v["lines"]][0] == "recordings_scored_on_both" and all(x["pass"] for x in v["lines"])
    refs, res = y8_inputs(wer_pc_extra=1)
    v = Y.verdict(Y.score(refs, res, proto), proto)
    assert not v["pass"] and [x["rule"] for x in v["lines"] if not x["pass"]] == ["wer_pc_minus_apple"]
    refs, res = y8_inputs(lag_pc=150.0)
    v = Y.verdict(Y.score(refs, res, proto), proto)
    assert [x["rule"] for x in v["lines"] if not x["pass"]] == ["lag_p50_pc_minus_apple_ms"]
    refs, res = y8_inputs(lag_pc=250.0)
    v = Y.verdict(Y.score(refs, res, proto), proto)
    assert {x["rule"] for x in v["lines"] if not x["pass"]} == {"lag_p50_pc_minus_apple_ms", "lag_p90_pc_minus_apple_ms"}


def test_y8_incomplete_run_fails_and_table_has_no_text(capsys):
    proto = G.load_protocol()
    refs, res = y8_inputs(n=7)
    t = Y.score(refs, res, proto)
    v = Y.verdict(t, proto)
    assert not v["pass"] and not v["lines"][0]["pass"]
    txt = Y.render(t, v)
    assert "FAIL" in txt and "one two three" not in txt
    t0 = Y.score(refs, {Y.BASE: {}, Y.CAND: {}}, proto)
    assert not Y.verdict(t0, proto)["pass"] and "Y8 FAIL" in Y.render(t0, Y.verdict(t0, proto))


def test_y8_cli_roundtrip(tmp_path, capsys):
    refs, res = y8_inputs()
    (tmp_path / "refs.json").write_text(json.dumps(refs))
    (tmp_path / "res.json").write_text(json.dumps(res))
    rc = Y.main(["--refs", str(tmp_path / "refs.json"), "--results", str(tmp_path / "res.json"), "--out", str(tmp_path / "t.json")])
    out = capsys.readouterr().out
    assert rc == 0 and "Y8 PASS" in out and "apple_speechtranscriber" in out and "pc_qwen3_asr" in out
    assert "one two three" not in (tmp_path / "t.json").read_text()


def test_collect_measures_lag_after_end_of_speech():
    ticks = iter([0.0, 2.35])
    got = Y.collect(lambda p: "text", {"r1": ("/a.flac", 2.0)}, clock=lambda: next(ticks))
    assert got["r1"]["lag_ms"] == pytest.approx(350.0)
