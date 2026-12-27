import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "queue"))

import confirm as CF  # noqa: E402
import promote as PR  # noqa: E402
import verify_eval as VE  # noqa: E402

NIGHT = "20261124"
PROTO = {"_sha256": "a" * 64, "_sha256_v2": "b" * 64,
         "confirm": {"required": True, "seeds": 2, "vary": ["data_order", "lora_init"], "exempt_arms": ["R5"]}}


def dec(gain=0.10, seed=1, ok=True, dh="d1", **kw):
    r = {"night": NIGHT, "model": "rw", "arm": "R1", "verdict": "would_promote" if ok else "would_not", "failing": [],
         "dataset_sha256": dh, "protocol_sha256": "a" * 64, "protocol_v2_sha256": "b" * 64, "seed": seed,
         "gate_raw": {"decision": "promote" if ok else "reject", "numbers": {"primary": {"metric": "ab", "gain": gain}}},
         "adapter": "ad1", "coach_gate_pass": True, "coach_adapter": "ad1"}
    r.update(kw)
    return r


def put(state, rec, seed2=False):
    p = CF.decision_path(state, rec["night"], rec["model"], seed2)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(rec))


def lock_ok(state, night="2026-11-24", ok=True):
    d = state / "lock"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{night}.json").write_text(json.dumps({"promotion_allowed": ok, "end": {"digest": "x" * 64}}))


def cfg(tmp, on=True):
    p = tmp / "config.toml"
    p.write_text(f"promote_enabled = {'true' if on else 'false'}\n")
    return p


def run(tmp, **kw):
    kw.setdefault("hooks", {"rw": lambda r: {"stub": 1}})
    kw.setdefault("test_mode", True)
    kw.setdefault("protocol", PROTO)
    kw.setdefault("results_fn", lambda e: None)
    cp = kw.pop("config_path", None) or cfg(tmp)
    return PR.promote(NIGHT, "rw", config_path=cp, state_dir=tmp / "state", **kw)


def test_seed2_fail_after_seed1_pass_is_keep():
    r = CF.evaluate(dec(), dec(seed=2, ok=False), protocol=PROTO)
    assert r["verdict"] == "KEEP" and "seed 2 failed" in r["reason"]


def test_lower_of_two_and_pass():
    r = CF.evaluate(dec(0.10), dec(0.06, seed=2), protocol=PROTO)
    assert r["verdict"] == "PROMOTE" and r["delta"] == pytest.approx(0.06)
    r = CF.evaluate(dec(0.04), dec(0.09, seed=2), protocol=PROTO)
    assert r["delta"] == pytest.approx(0.04)


def test_pending_without_seed2_and_hash_mismatch_and_same_seed():
    assert CF.evaluate(dec(), None, protocol=PROTO)["verdict"] == "PENDING"
    assert CF.evaluate(dec(), dec(seed=2, dh="other"), protocol=PROTO)["verdict"] == "KEEP"
    assert CF.evaluate(dec(seed=1), dec(seed=1), protocol=PROTO)["verdict"] == "KEEP"


def test_seed1_fail_is_keep_and_r5_exempt():
    assert CF.evaluate(dec(ok=False), dec(seed=2), protocol=PROTO)["verdict"] == "KEEP"
    assert CF.evaluate(dec(arm="R5"), None, arm="R5", protocol=PROTO)["verdict"] == "PROMOTE"


def test_schedule_same_night_next_slot_and_none():
    kw = dict(night=NIGHT, model="rw", minutes_needed=30, protocol=PROTO)
    s = CF.schedule(dec(), minutes_free_tonight=45, **kw)
    assert s["action"] == "same_night" and s["dataset_sha256"] == "d1" and s["vary"] == ["data_order", "lora_init"]
    s = CF.schedule(dec(), minutes_free_tonight=10, next_free_night="20261125", **kw)
    assert s["action"] == "next_slot" and s["run_night"] == "20261125"
    assert CF.schedule(dec(ok=False), minutes_free_tonight=99, **kw)["action"] == "none"
    assert CF.schedule(dec(dataset_sha256=None), minutes_free_tonight=99, **kw)["action"] == "blocked"


def test_candidate_count(tmp_path):
    import datetime as dt
    d = dt.date(2026, 11, 24)
    assert CF.count_candidate("rw_gate", tmp_path, d) == 1
    assert CF.count_candidate("rw_gate", tmp_path, d) == 2
    CF.count_candidate("asr_gate", tmp_path, d)
    assert CF.candidate_counts(tmp_path, d) == {"asr_gate": 1, "rw_gate": 2}


def test_stub_agent_call_is_refused(tmp_path):
    state = tmp_path / "state"
    put(state, dec())
    put(state, dec(seed=2, gain=0.08), seed2=True)
    lock_ok(state)
    p = subprocess.run([sys.executable, str(ROOT / "queue/promote.py"), "--night", NIGHT, "--model", "rw",
                        "--config", str(cfg(tmp_path)), "--state", str(state)],
                       capture_output=True, text=True, env={"PATH": "/usr/bin:/bin"})
    assert p.returncode == 3 and "not called by the scheduled task" in p.stdout
    assert not (state / "ledger").exists()
    print("agent call:", p.stdout.strip())


def test_marker_env_alone_is_not_enough():
    assert not PR.caller_is_scheduled_task({"VI_SCHEDULED_TASK": "1"}, parent_cmd="zsh -c python agent.py")
    assert not PR.caller_is_scheduled_task({}, parent_cmd="python queue/run.py")
    assert PR.caller_is_scheduled_task({"VI_SCHEDULED_TASK": "1"}, parent_cmd="python queue/run.py --night")


def test_cli_test_mode_needs_tmp_state():
    p = subprocess.run([sys.executable, str(ROOT / "queue/promote.py"), "--night", NIGHT, "--model", "rw", "--test",
                        "--state", str(ROOT / "state")], capture_output=True, text=True)
    assert p.returncode == 3 and "$TMPDIR" in p.stdout


def test_promote_enabled_false_refuses(tmp_path):
    state = tmp_path / "state"
    put(state, dec()); put(state, dec(seed=2), seed2=True); lock_ok(state)
    r = run(tmp_path, config_path=cfg(tmp_path, on=False))
    assert not r["promoted"] and "promote_enabled" in r["refused"]
    assert not PR.promote_enabled(tmp_path / "missing.toml")


def test_repo_config_promote_enabled_false():
    assert PR.promote_enabled(ROOT / "config.toml") is False


def test_lock_not_allowed_refuses(tmp_path):
    state = tmp_path / "state"
    put(state, dec()); put(state, dec(seed=2), seed2=True)
    r = run(tmp_path)
    assert "verify_eval" in r["refused"]
    lock_ok(state, ok=False)
    assert "verify_eval" in run(tmp_path)["refused"]


def test_seed2_missing_or_failed_refuses(tmp_path):
    state = tmp_path / "state"
    put(state, dec()); lock_ok(state)
    assert "PENDING" in run(tmp_path)["refused"]
    put(state, dec(seed=2, ok=False), seed2=True)
    assert "KEEP" in run(tmp_path)["refused"]


def test_protocol_hash_mismatch_refuses(tmp_path):
    state = tmp_path / "state"
    put(state, dec(protocol_v2_sha256="c" * 64)); put(state, dec(seed=2), seed2=True); lock_ok(state)
    assert "protocol hash" in run(tmp_path)["refused"]


def test_rewriter_needs_coach_gate_same_adapter(tmp_path):
    state = tmp_path / "state"
    put(state, dec(coach_adapter="other")); put(state, dec(seed=2), seed2=True); lock_ok(state)
    assert "coach gate" in run(tmp_path)["refused"]


def test_default_hooks_unwired_refuse(tmp_path):
    state = tmp_path / "state"
    put(state, dec()); put(state, dec(seed=2), seed2=True); lock_ok(state)
    r = run(tmp_path, hooks=PR.default_hooks())
    assert not r["promoted"] and "not wired" in r["refused"]


def test_promote_writes_ledger_and_result(tmp_path):
    state = tmp_path / "state"
    put(state, dec(0.10)); put(state, dec(0.06, seed=2), seed2=True); lock_ok(state)
    got = []
    r = run(tmp_path, results_fn=got.append)
    assert r["promoted"] and r["delta"] == pytest.approx(0.06)
    line = json.loads((state / "ledger" / "promote.jsonl").read_text().splitlines()[-1])
    for k in PR.LEDGER_FIELDS_V1 + ("protocol_v2_sha256", "verify_eval_digest"):
        assert k in line
    assert line["verify_eval_digest"] == "x" * 64
    assert got[0]["verdict"] == "PROMOTE" and got[0]["model"] == "rw"


def test_failed_swap_is_reported_not_promoted(tmp_path):
    state = tmp_path / "state"
    put(state, dec()); put(state, dec(seed=2), seed2=True); lock_ok(state)
    def boom(rec): raise OSError("x")
    got = []
    r = run(tmp_path, hooks={"rw": boom}, results_fn=got.append)
    assert not r["promoted"] and r["error"].startswith("swap failed") and got[0]["verdict"] == "KEEP"
    assert not (state / "ledger").exists()


def test_promote_py_is_in_lock_list():
    assert "queue/promote.py" in VE.LOCK_PATHS
