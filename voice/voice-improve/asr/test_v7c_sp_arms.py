import copy
import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

VI = Path(__file__).resolve().parent.parent
for p in (os.path.expanduser("~/cluster/prompt-coach/asr"), os.path.expanduser("~/cluster/prompt-coach/lab"), str(VI)):
    if p not in sys.path:
        sys.path.insert(0, p)
from asrlab import nightly as N  # noqa: E402
from synth.pool import Pool  # noqa: E402

TEXT = "this is a short test sentence"
SHA = hashlib.sha256(TEXT.encode()).hexdigest()


def real(n=30, secs=20.0, prefix="r"):
    return [{"key": f"{prefix}{i}", "audio": f"/x/{prefix}{i}.flac", "text": TEXT, "secs": secs} for i in range(n)]


def keyset(rows):
    return sorted(x["key"] for x in rows)


def make_pool(tmp, n=200, secs=10.0, src_prefix="r", n_src=30):
    sets = tmp / "sets"
    sets.mkdir(exist_ok=True)
    pool = Pool(tmp / "pool", sets_dir=sets)
    for i in range(n):
        pool.add({"id": f"syn-asr-pocket-{i:04d}", "source_id": f"{src_prefix}{i % n_src}", "engine": ("pocket", "voxcpm2")[i % 2],
                  "date": "2026-11-28", "verdict": "keep", "sha256": f"{i:064x}", "synthetic": True, "kind": "asr",
                  "audio_path": f"/s/syn{i}.flac", "dur_s": secs, "text_sha256": SHA})
    return pool


def replay_rows(n=200, secs=10.0, split="train"):
    return [{"key": f"rp{i}", "audio": f"/r/rp{i}.wav", "text": "public", "secs": secs, "split": split,
             "source": ("earnings22", "voxpopuli")[i % 2]} for i in range(n)]


def test_shares_come_from_arms_toml():
    assert [N.sp_shares(VI, a)["synthetic_pct"] for a in ("S0", "S25", "S50", "S75")] == [0, 25, 50, 75]
    assert [N.sp_shares(VI, a)["replay_pct"] for a in ("P0", "P10", "P25")] == [0, 10, 25]
    assert N.sp_shares(VI, "S0")["same_steps_as"] == "S25"
    assert N.sp_shares(VI, "P10")["forgetting_veto"] and not N.sp_shares(VI, "S25")["forgetting_veto"]
    with pytest.raises(ValueError):
        N.sp_shares(VI, "A1")


@pytest.mark.parametrize("arm,pct", [("S25", 25), ("S50", 50), ("S75", 75)])
def test_synthetic_share_by_minutes_real_whole_and_first(tmp_path, arm, pct):
    r = real()
    before = copy.deepcopy(r)
    rows, mix = N.sp_rows(VI, arm, r, pool=make_pool(tmp_path))
    assert keyset(rows[: len(r)]) == keyset(r) and r == before
    assert mix["synthetic_pct_actual"] == pytest.approx(pct, abs=2.0) and mix["synthetic_pct"] == pct
    assert all(x["synthetic"] and x["key"].startswith("syn-") and x["text"] == TEXT for x in rows[len(r):])
    assert mix["replay_pct"] == 0 and mix["synthetic_engines"] == ["pocket", "voxcpm2"]


def test_s0_is_real_only_with_s25_steps(tmp_path):
    pool = make_pool(tmp_path)
    s0, m0 = N.sp_rows(VI, "S0", real(), pool=pool)
    s25, _ = N.sp_rows(VI, "S25", real(), pool=pool)
    assert keyset(s0) == keyset(real()) and len(s0) == 30 and m0["synthetic_pct"] == 0
    assert m0["steps"] == N.train_steps(len(s25)) and len(s25) > len(s0) and m0["same_steps_as"] == "S25"


def test_unresolved_or_mismatched_synthetic_text_is_dropped():
    r = real(3)
    ents = [{"id": "syn-a", "source_id": "r0", "audio_path": "/s/a.flac", "dur_s": 5, "text_sha256": SHA},
            {"id": "syn-b", "source_id": "zz", "audio_path": "/s/b.flac", "dur_s": 5, "text_sha256": SHA},
            {"id": "syn-c", "source_id": "r1", "audio_path": "/s/c.flac", "dur_s": 5, "text_sha256": "0" * 64},
            {"id": "syn-d", "source_id": "r2", "audio_path": "/s/d.flac", "dur_s": 5}]
    assert [x["key"] for x in N.synthetic_rows(ents, r)] == ["syn-a"]
    v = [{"key": "voice-u7", "audio": "/v.flac", "text": TEXT, "secs": 3}]
    assert len(N.synthetic_rows([{**ents[0], "source_id": "u7"}], v)) == 1


def test_short_pool_is_refused_not_mislabelled(tmp_path):
    rows, mix = N.sp_rows(VI, "S75", real(), pool=make_pool(tmp_path, n=5))
    assert rows == [] and mix["short"] == "synthetic pool short"


def test_pool_read_only_through_mix():
    src = Path(N.__file__).read_text()
    assert src.count(".entries(") == src.count("led.entries(")
    assert "pool.mix(" in src and "index.jsonl" not in src


def test_replay_share_train_split_only_and_eval_rows_refused():
    vox = json.loads((VI / "eval/sets/asr_noreg_voxpopuli.json").read_text())["items"][0]
    rp = replay_rows() + replay_rows(20, split="test") + [
        {"key": vox["id"], "audio": "/r/other.wav", "text": "x", "secs": 10, "split": "train", "source": "voxpopuli"},
        {"key": "new", "audio": "/elsewhere/" + Path(vox["audio"]).name, "text": "x", "secs": 10, "split": "train",
         "source": "voxpopuli"}]
    rows, mix = N.sp_rows(VI, "P10", real(), replay=rp)
    assert mix["replay_pct_actual"] == pytest.approx(10, abs=2.0) and mix["replay_refused_eval"] == 2
    assert mix["replay_refused_split"] == 20 and keyset(rows[:30]) == keyset(real())
    assert all(x["split"] == "train" for x in rows[30:])
    rows25, mix25 = N.sp_rows(VI, "P25", real(), replay=rp)
    assert mix25["replay_pct_actual"] == pytest.approx(25, abs=2.0)
    p0, m0 = N.sp_rows(VI, "P0", real(), replay=rp)
    assert keyset(p0) == keyset(real()) and len(p0) == 30 and m0["replay_pct"] == 0


def test_no_replay_manifest_means_no_candidate():
    rows, mix = N.sp_rows(VI, "P10", real(), replay=[])
    assert rows == [] and mix["short"] == "replay manifest short"


def test_forgetting_veto_uses_the_aa_floor():
    ch = {"wer_noreg_earnings22": 0.10, "wer_noreg_voxpopuli": 0.08}
    aa = {"gaps": {"wer_noreg_earnings22": 0.01, "wer_noreg_voxpopuli": 0.01}}
    assert N.forgetting_veto(ch, {"wer_noreg_earnings22": 0.105, "wer_noreg_voxpopuli": 0.08}, aa) == []
    assert N.forgetting_veto(ch, {"wer_noreg_earnings22": 0.13, "wer_noreg_voxpopuli": 0.08}, aa) == \
        ["veto:forgetting_wer_noreg_earnings22"]
    assert len(N.forgetting_veto(ch, ch, None)) == 2


def test_no_synthetic_in_eval(tmp_path):
    rows, _ = N.sp_rows(VI, "S25", real(), pool=make_pool(tmp_path))
    gate = [{"id": "g1", "session": "s", "audio": "/g/g1.flac", "ref": "x"}]
    assert N.no_synthetic_in_eval(VI, gate, rows)["ok"]
    syn = rows[-1]
    for bad in ({"id": "syn-x", "audio": "/g/x.flac"}, {"id": "g2", "audio": syn["audio"]}, {"id": syn["key"], "audio": "/g"},
                {"id": "g3", "audio": "/g/3.flac", "synthetic": True}):
        with pytest.raises(N.EvalContamination):
            N.no_synthetic_in_eval(VI, gate + [bad], rows)
    vox = json.loads((VI / "eval/sets/asr_noreg_voxpopuli.json").read_text())["items"][0]["id"]
    with pytest.raises(N.EvalContamination):
        N.no_synthetic_in_eval(VI, gate, rows + [{**syn, "key": "syn-z", "source_id": vox}])


def test_guard_never_opens_eval_locked():
    src = Path(N.__file__).read_text()
    assert '"eval/locked' not in src and "'eval/locked" not in src and '"locked"' not in src


def live_rows(n=45, secs=20.0):
    return [{"utt": f"u{i}", "src": "live", "asr": {"text": TEXT, "audio_secs": secs}, "day": "2026-11-28"} for i in range(n)]


@pytest.fixture
def env(tmp_path, monkeypatch):
    r = tmp_path / "coach"
    (r / "data").mkdir(parents=True)
    vi = tmp_path / "vi"
    (vi / "board").mkdir(parents=True)
    os.symlink(VI / "eval", vi / "eval")
    os.symlink(VI / "queue", vi / "queue")
    os.symlink(VI / "synth", vi / "synth")
    monkeypatch.setattr(N, "dictation_rows", lambda root: [])
    monkeypatch.setattr(N, "voice_manifest", lambda cr, chosen, out: [
        {"key": f"voice-{c['utt']}", "audio": str(out / f"{c['utt']}.flac"), "text": c["text"], "secs": c["secs"]} for c in chosen])
    monkeypatch.setattr(N, "gate_items", lambda vi_, root: [])
    return r, vi, tmp_path


def run(env, arm, monkeypatch, **kw):
    r, vi, tmp = env
    seen = {}

    def tr(man, steps, out):
        seen.update(steps=steps, rows=[json.loads(x) for x in man.read_text().splitlines()])
        return {"steps": steps, "keys_ok": False}
    rec = N.voice_cycle(r, vi, tmp, voice_source=lambda c: live_rows(), champion=dict, arm=arm, day="2026-11-28",
                        trainer=tr, **kw)
    return rec, seen


def test_cycle_s25_logs_mix_guard_and_dataset_hash(env, monkeypatch):
    pool = make_pool(env[2], src_prefix="u")
    rec, seen = run(env, "S25", monkeypatch, synth_pool_obj=pool)
    m = rec["data_mix"]
    assert m["synthetic_pct"] == 25 and m["synthetic_pct_actual"] == pytest.approx(25, abs=2.0) and m["replay_pct"] == 0
    assert rec["eval_guard"]["ok"] and len(rec["dataset_sha256"]) == 64 and m["steps"] == seen["steps"]
    assert sum(1 for x in seen["rows"] if x.get("synthetic")) == m["synthetic_rows"] > 0
    assert (env[1] / "state/decisions/20261128-asr-S25-d100.json").exists()


def test_cycle_s0_trains_real_only_with_s25_steps(env, monkeypatch):
    pool = make_pool(env[2], src_prefix="u")
    _, s25 = run(env, "S25", monkeypatch, synth_pool_obj=pool)
    rec, s0 = run(env, "S0", monkeypatch, synth_pool_obj=pool)
    assert s0["steps"] == s25["steps"] and not any(x.get("synthetic") for x in s0["rows"]) and len(s0["rows"]) == 45


def test_cycle_p10_without_manifest_is_no_candidate(env, monkeypatch):
    rec, seen = run(env, "P10", monkeypatch, replay_source=lambda: [])
    assert rec["verdict"] == "no_candidate" and rec["why"] == "replay manifest short" and not seen


def test_cycle_p10_smoke_row(env, monkeypatch):
    rec, seen = run(env, "P10", monkeypatch, replay_source=lambda: replay_rows())
    assert rec["data_mix"]["replay_pct_actual"] == pytest.approx(10, abs=2.0) and rec["data_mix"]["synthetic_pct"] == 0
    assert sum(1 for x in seen["rows"] if x.get("replay")) == rec["data_mix"]["replay_rows"] > 0


def test_cycle_stops_before_training_if_a_scoring_item_is_synthetic(env, monkeypatch):
    monkeypatch.setattr(N, "gate_items", lambda vi_, root: [{"id": "syn-asr-pocket-0001", "session": "s", "audio": "/a", "ref": "x"}])
    with pytest.raises(N.EvalContamination):
        run(env, "S25", monkeypatch, synth_pool_obj=make_pool(env[2], src_prefix="u"))


def test_confirm_handoff_only_for_two_seed_arms(env):
    vi = env[1]
    rec = {"verdict": "would_promote", "failing": [], "dataset_sha256": "a" * 64}
    assert N.confirm_handoff(vi, rec, "S0", "2026-11-28", N.sp_shares(vi, "S0"))["action"] == "none"
    req = N.confirm_handoff(vi, rec, "S25", "2026-11-28", N.sp_shares(vi, "S25"))
    assert req["action"] == "next_slot" and req["arm"] == "S25" and Path(req["path"]).exists()
    assert N.confirm_handoff(vi, {**rec, "verdict": "would_not"}, "S25", "2026-11-28",
                             N.sp_shares(vi, "S25"))["action"] == "none"
