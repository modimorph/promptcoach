import pathlib
import subprocess
import sys

BOARD = pathlib.Path(__file__).resolve().parents[1]
S = BOARD / "samples"
sys.path.insert(0, str(BOARD))
import boardlib as BL  # noqa: E402
import build_board as BB  # noqa: E402
import voice_lines as VL  # noqa: E402


def _sample():
    return BL.load_json(S / "sample_baselines.json"), BL.load_json(S / "sample_aa.json"), BL.load_results(S / "sample_results.jsonl")


def test_board_has_one_results_row_per_arm_and_all_parts(tmp_path):
    base, aa, rows = _sample()
    h = BB.build(base, aa, rows)
    d, night = BL.last_night(rows)
    assert d == "2026-11-25" and sorted(r["arm"] for r in night) == ["R4-s1", "R5-scale0.5", "S25-s1", "S50-s1", "T1"]
    for r in night:
        assert h.count(f"<td>{r['arm']}<td>") == 1
    for part in ("day 0", "MDE band", "Dose-response", "Synthetic share", "General replay", "synthetic 25%", "SKIPPED: data", "cheap baseline"):
        assert part in h, part
    assert "C-pool" in h and "domain" not in BL.cpool_label(rows) and h.count("<svg") >= 6
    assert "Rewriter" in h and "ASR" in h and "TTS" in h


def test_build_with_nothing_measured_does_not_crash():
    h = BB.build({}, {}, [])
    assert "No results log yet" in h and "C-pool: not run yet" in h


def test_cli_builds_index_from_json(tmp_path):
    out = tmp_path / "index.html"
    r = subprocess.run([sys.executable, str(BOARD / "build_board.py"), "--base", str(S / "sample_baselines.json"), "--aa", str(S / "sample_aa.json"),
                        "--results", str(S / "sample_results.jsonl"), "--out", str(out)], capture_output=True, text=True)
    assert r.returncode == 0 and out.stat().st_size > 3000


def test_voice_lines_three_plus_arms_line():
    base, aa, rows = _sample()
    ls = BL.voice_lines(base, aa, rows) + [BL.arms_line(rows)]
    assert len(ls) == 4 and ls[0].startswith("Voice rewriter") and ls[1].startswith("Voice asr") and ls[2].startswith("Voice tts")
    assert "promoted 1, kept 3, skipped 1" in ls[3]
    assert "champion R5-scale0.5" in ls[0] and "MDE" in ls[1] and "cheap" in ls[2]
    print("\n".join(ls))


def test_voice_lines_dry_run_cli_with_missing_files(tmp_path):
    r = subprocess.run([sys.executable, str(BOARD / "voice_lines.py"), "--dry-run", "--dir", str(tmp_path)], capture_output=True, text=True)
    assert r.returncode == 0 and len(r.stdout.strip().splitlines()) == 4 and "no results log yet" in r.stdout
