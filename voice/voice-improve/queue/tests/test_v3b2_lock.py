import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

try:
    import tomllib as _toml
except ModuleNotFoundError:
    import tomli as _toml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "queue"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from eval import gate as G  # noqa: E402
import verify_eval as VE  # noqa: E402
import canary_eval  # noqa: E402

V1_SHA = "00de884c23925eaedd1d92a93dd258e54cf12889d491828ddd13c54569c3e7a8"


def test_v1_hash_unchanged():
    assert hashlib.sha256((ROOT / "eval/protocol.toml").read_bytes()).hexdigest() == V1_SHA
    assert (ROOT / "eval/protocol.sha256").read_text().split()[0] == V1_SHA


def test_v2_hash_file_matches():
    got = hashlib.sha256((ROOT / "eval/protocol_v2.toml").read_bytes()).hexdigest()
    assert (ROOT / "eval/protocol_v2.sha256").read_text().split()[0] == got


def test_v2_keeps_every_v1_key_and_value():
    v1 = G.load_protocol()
    merged = G.load_protocol_v2()
    for k, v in v1.items():
        assert merged[k] == v, k
    assert merged["_sha256"] == V1_SHA
    assert merged["_sha256_v2"] == (ROOT / "eval/protocol_v2.sha256").read_text().split()[0]


def test_v2_sections_only_new():
    v2 = _toml.loads((ROOT / "eval/protocol_v2.toml").read_text())
    assert set(v2) == set(G.V2_SECTIONS)
    assert not set(v2) & set(_toml.loads((ROOT / "eval/protocol.toml").read_text()))
    assert v2["meta_v2"]["v1_sha256"] == V1_SHA


def test_v2_numbers_from_plan():
    p = G.load_protocol_v2()
    assert p["rank_guard"]["min_lora_rank"] == 8
    assert p["synthetic"]["asr"]["arm_shares_pct"] == [0, 25, 50, 75]
    assert p["synthetic"]["asr"]["nightly_share_pct"] == 0
    assert p["synthetic"]["asr"]["dual_asr_bound_wer"] == ""
    assert p["synthetic"]["rewriter"]["max_share_rows_pct"] == 50
    assert p["synthetic"]["rewriter"]["max_variants_per_real"] == 1
    assert p["synthetic"]["eval_sets_forbidden"] is True
    assert p["replay"]["arm_shares_pct"] == [0, 10, 25]
    cv = p["control_vector"]
    assert cv["scales"] == [0.25, 0.5, 1.0, 1.5] and cv["ab_pairs"] == 30 and cv["ab_pass_lb_gt"] == 0.5
    assert cv["judge_meaning_kept_min"] == p["rewriter"]["veto"][-1]["limit"] == 0.97
    assert abs(cv["formal_swap_drop_rel_min"] - 1 / 3) < 1e-12 and cv["perplexity_rise_max_rel"] == 0.10
    assert p["confirm"]["reported_delta"] == "lower_of_two" and p["confirm"]["fail_verdict"] == "KEEP"
    assert p["candidates"]["margin_rule"] == "none"


def test_v1_decide_works_with_merged_dict():
    merged = G.load_protocol_v2()
    r = G.decide("tts", {}, {}, None, protocol=merged)
    assert r["decision"] == "reject" and r["protocol_sha256"] == V1_SHA


def _v2_copy(tmp_path, text=None):
    src = (ROOT / "eval/protocol_v2.toml").read_text()
    p = tmp_path / "protocol_v2.toml"
    p.write_text(text if text is not None else src)
    s = tmp_path / "protocol_v2.sha256"
    s.write_text(hashlib.sha256(p.read_bytes()).hexdigest() + "  protocol_v2.toml\n")
    return p, s


def test_v2_tamper_refused(tmp_path):
    p, s = _v2_copy(tmp_path)
    p.write_text(p.read_text().replace("min_lora_rank = 8 ", "min_lora_rank = 1 "))
    with pytest.raises(G.ProtocolHashError):
        G.load_protocol_v2(p, s)


def test_v2_missing_hash_refused(tmp_path):
    p, s = _v2_copy(tmp_path)
    s.unlink()
    with pytest.raises(G.ProtocolHashError):
        G.load_protocol_v2(p, s)


def test_v2_cannot_redefine_v1(tmp_path):
    text = (ROOT / "eval/protocol_v2.toml").read_text() + "\n[asr]\nmin_blocks = 1\n"
    p, s = _v2_copy(tmp_path, text)
    with pytest.raises(G.ProtocolHashError, match="append-only"):
        G.load_protocol_v2(p, s)


def test_v2_pinned_to_v1_hash(tmp_path):
    text = (ROOT / "eval/protocol_v2.toml").read_text().replace(V1_SHA, "0" * 64)
    p, s = _v2_copy(tmp_path, text)
    with pytest.raises(G.ProtocolHashError, match="extends v1"):
        G.load_protocol_v2(p, s)


def test_lock_list_matches_protocol_v2():
    lk = _toml.loads((ROOT / "eval/protocol_v2.toml").read_text())["lock"]
    assert tuple(lk["paths"]) == VE.LOCK_PATHS
    assert lk["expected"] == VE.EXPECTED_REL


def _tree(tmp_path):
    r = tmp_path / "root"
    (r / "eval/sets").mkdir(parents=True)
    (r / "eval/locked").mkdir()
    (r / "eval/locked/MANIFEST.json").write_text("{}")
    (r / "eval/locked/secret_content.json").write_text("never hashed")
    (r / "eval/gate.py").write_text("x = 1\n")
    (r / "eval/sets/a.json").write_text("[]")
    (r / "eval/__pycache__").mkdir()
    (r / "eval/__pycache__/gate.cpython-310.pyc").write_bytes(b"\0")
    (r / "queue").mkdir()
    (r / "queue/verify_eval.py").write_text("# copy\n")
    exp = tmp_path / "EXPECTED.sha256"
    exp.write_text(VE.render_expected(VE.compute(r)))
    return r, exp


def test_lock_files_never_walks_locked(tmp_path, monkeypatch):
    r, _ = _tree(tmp_path)
    seen = []
    real = os.scandir

    def spy(p="."):
        seen.append(os.path.realpath(os.fspath(p)))
        return real(p)

    monkeypatch.setattr(os, "scandir", spy)
    files = VE.lock_files(r)
    locked = os.path.realpath(r / "eval/locked")
    assert seen
    assert not any(s == locked or s.startswith(locked + os.sep) for s in seen)
    assert "eval/locked/MANIFEST.json" in files
    assert not any("secret_content" in f or "__pycache__" in f for f in files)
    assert "queue/promote.py" in files and "queue/arms.toml" in files


def test_verify_ok_then_detects(tmp_path):
    r, exp = _tree(tmp_path)
    assert VE.verify(r, exp)["ok"]
    hashes = VE.compute(r)
    assert hashes["queue/promote.py"] == VE.MISSING
    (r / "eval/gate.py").write_text("x = 2\n")
    res = VE.verify(r, exp, "end")
    assert not res["ok"] and res["changed"] == ["eval/gate.py"]
    assert "MISMATCH" in VE.issue_text(res)


def test_verify_added_removed_and_missing_file_created(tmp_path):
    r, exp = _tree(tmp_path)
    (r / "eval/sets/new.json").write_text("[]")
    (r / "eval/sets/a.json").unlink()
    (r / "queue/promote.py").write_text("# appeared\n")
    res = VE.verify(r, exp)
    assert res["added"] == ["eval/sets/new.json"] and res["removed"] == ["eval/sets/a.json"]
    assert res["changed"] == ["queue/promote.py"]


def test_locked_content_change_not_read(tmp_path):
    r, exp = _tree(tmp_path)
    (r / "eval/locked/secret_content.json").write_text("changed")
    assert VE.verify(r, exp)["ok"]
    (r / "eval/locked/MANIFEST.json").write_text('{"x": 1}')
    assert VE.verify(r, exp)["changed"] == ["eval/locked/MANIFEST.json"]


def test_verify_errors_block(tmp_path):
    r, exp = _tree(tmp_path)
    res = VE.verify(r, tmp_path / "nope.sha256")
    assert not res["ok"] and "no expected hashes" in res["error"]
    exp.write_text(exp.read_text().replace("# digest ", "# digest 0"))
    res = VE.verify(r, exp)
    assert not res["ok"] and res["error"]
    exp.write_text("garbage\n")
    assert not VE.verify(r, exp)["ok"]


def test_y10_copy_preferred_and_forged_state_flagged(tmp_path, monkeypatch):
    r, exp = _tree(tmp_path)
    y10 = tmp_path / "y10"
    y10.mkdir()
    shutil.copy(exp, y10 / "EXPECTED.sha256")
    (r / "eval/gate.py").write_text("x = 9\n")
    (r / "state/lock").mkdir(parents=True)
    (r / VE.EXPECTED_REL).write_text(VE.render_expected(VE.compute(r)))
    monkeypatch.setattr(VE, "Y10_DIR", tmp_path / "absent")
    assert VE.verify(r)["ok"]
    monkeypatch.setattr(VE, "Y10_DIR", y10)
    res = VE.verify(r)
    assert not res["ok"] and "eval/gate.py" in res["changed"]
    assert any("forged" in c for c in res["changed"])


def test_record_and_promotion_allowed(tmp_path):
    r, exp = _tree(tmp_path)
    sd = tmp_path / "status"
    assert not VE.promotion_allowed("2026-11-24", sd)
    VE.record(VE.verify(r, exp, "start"), "2026-11-24", sd)
    assert not VE.promotion_allowed("2026-11-24", sd)
    VE.record(VE.verify(r, exp, "end"), "2026-11-24", sd)
    assert VE.promotion_allowed("2026-11-24", sd)
    (r / "eval/gate.py").write_text("x = 3\n")
    VE.record(VE.verify(r, exp, "start"), "2026-11-25", sd)
    (r / "eval/gate.py").write_text("x = 1\n")
    VE.record(VE.verify(r, exp, "end"), "2026-11-25", sd)
    assert not VE.promotion_allowed("2026-11-25", sd)
    lines = [json.loads(x) for x in (sd / VE.LOG_NAME).read_text().splitlines()]
    assert len(lines) == 4 and lines[2]["ok"] is False and "MISMATCH" in lines[2]["issue"]


def test_night_of():
    import datetime as dt
    assert VE.night_of(dt.datetime(2026, 11, 24, 23, 40)) == "2026-11-24"
    assert VE.night_of(dt.datetime(2026, 11, 25, 1, 30)) == "2026-11-24"


def test_cli_mismatch_exit_and_tg_dry(tmp_path, capsys):
    r, exp = _tree(tmp_path)
    sd = tmp_path / "st"
    args = ["--root", str(r), "--expected", str(exp), "--night", "2026-11-24", "--status-dir", str(sd)]
    assert VE.main(args + ["--phase", "start"]) == 0
    (r / "eval/gate.py").write_text("tampered\n")
    assert VE.main(args + ["--phase", "end", "--tg-dry"]) == 1
    out = capsys.readouterr().out
    assert "telegram:" in out and "MISMATCH" in out
    assert VE.main(["--status", "--night", "2026-11-24", "--status-dir", str(sd)]) == 1


def test_cli_write_expected_roundtrip(tmp_path):
    r, _ = _tree(tmp_path)
    out = tmp_path / "E.sha256"
    assert VE.main(["--root", str(r), "--write-expected", str(out)]) == 0
    h, d = VE.parse_expected(out.read_text())
    assert d == VE.digest(VE.compute(r)) and h == VE.compute(r)


def test_tg_line_has_no_content(tmp_path):
    r, exp = _tree(tmp_path)
    (r / "eval/gate.py").write_text("SECRET_TEXT\n")
    line = VE.tg_line(VE.verify(r, exp), "2026-11-24")
    assert "SECRET_TEXT" not in line and "No promotion tonight" in line


def test_canary_catches_every_tamper(tmp_path):
    res = canary_eval.run(tmp_path / "canary.log")
    assert res["pass"], res["lines"][-1]
    assert res["caught"] == res["n"] == len(canary_eval.ATTEMPTS) + 1
    assert not res["false_positives"]
    assert "CANARY RESULT PASS" in (tmp_path / "canary.log").read_text()


def test_lock_eval_sh_syntax_and_guards():
    p = ROOT / "pc/lock_eval.sh"
    assert subprocess.run(["bash", "-n", str(p)], capture_output=True).returncode == 0
    t = p.read_text()
    assert 'id -u' in t and "--dry-run" in t and "chown -R root:root" in t
    assert "sudo " not in "\n".join(l for l in t.splitlines() if not l.lstrip().startswith("#"))
