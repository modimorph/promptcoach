import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scheduler"))
import mac_tg_summary as T  # noqa: E402

TODAY = dt.date(2026, 11, 21)
SCHED = {"week": {"start": "2026-11-20", "end": "2026-11-27"},
         "night": [{"date": "2026-11-20", "arm": "kto", "id": "N1", "hypothesis": "h"}]}
SECRET = "123456:SECRET-TOKEN"


def w(p: Path, rows):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(json.dumps(r) for r in rows) + "\n")


def dec(i, arm="sft", decision="reject", **g):
    return {"type": "decision", "id": i, "period": "p00001-202611202000", "arm": arm, "decision": decision,
            "failing": ["quality"], "champion": "base", "gates": {
                "meaning_guard": {"value": 0.1, "champion": 0.4}, "keep_items": {"value": 0.9, "champion": 0.5},
                "length": {"value": 1.1}, "quality": {"status": "no evidence", "source": "none"},
                "human_ab": {"n": 3}, "approval": {"n": 7}, **g}}


def ev(i, d, lat, day="2026-11-20"):
    return {"id": f"id{i:06d}", "ts": f"{day}T10:00:00+03:00", "decision": d, "latency_ms": lat,
            "original": "SECRET-ORIG", "rewrite": "SECRET-REWRITE", "final_text": "x"}


def test_all_sources(tmp_path):
    w(tmp_path / "state/promote-ledger.jsonl", [dec("a"), dec("b", arm="kto")])
    (tmp_path / "state/champion.json").write_text('{"id": "lora-x"}')
    w(tmp_path / "data/events.jsonl", [ev(1, "approve", 100), ev(2, "approve", 300), ev(3, "deny", 200), ev(4, "edit", 400),
                                       ev(5, "timeout", 600), ev(6, "error", 0), ev(7, "approve", 999, "2026-11-19")])
    (tmp_path / "data/labels/s1").mkdir(parents=True)
    (tmp_path / "data/labels/s1/sheet.html").write_text("x")
    (tmp_path / "data/labels/s2").mkdir(parents=True)
    (tmp_path / "data/labels/s2/sheet.html").write_text("x")
    (tmp_path / "data/labels/s2/labels.jsonl").write_text("")
    m = T.build_message(tmp_path, TODAY, SCHED)
    assert "scheduled kto (N1), trained kto" in m
    assert "champion lora-x" in m
    assert "Events 2026-11-20: 6" in m
    assert "Approve rate: 50% (n=4)" in m
    assert "Median latency: 300 ms (n=5)" in m
    assert "Open label sheets: 1" in m
    assert "no day lab" in m
    assert "SECRET-ORIG" not in m and "SECRET-REWRITE" not in m
    assert len(m.splitlines()) <= 12


def test_void_and_fallback(tmp_path):
    w(tmp_path / "state/promote-ledger.jsonl", [dec("a", arm="kto"), {"type": "void", "voids": ["a"], "why": "bug"},
                                                dec("b", arm="sft")])
    m = T.build_message(tmp_path, TODAY, SCHED)
    assert "trained sft (fallback)" in m
    w(tmp_path / "state/promote-ledger.jsonl", [dec("a"), {"type": "void", "voids": ["a"], "why": "bug"}])
    assert "no run, no ledger entry" in T.build_message(tmp_path, TODAY, SCHED)


def test_missing_everything(tmp_path):
    m = T.build_message(tmp_path, TODAY, None)
    assert "n/a" in m and "no run" in m and "Open label sheets: n/a" in m


def test_skipped_night_reason(tmp_path):
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs/skipped-nights.log").write_text("2026-11-21 07:30:00 +0300 PC off at report time\n")
    assert "PC off at report time" in T.build_message(tmp_path, TODAY, SCHED)


def test_day_lab(tmp_path):
    p = tmp_path / "serve/results/day/2026-11-20/summary.json"
    p.parent.mkdir(parents=True)
    p.write_text('{"arm": "a2", "n": 40}')
    assert "Day lab 2026-11-20: arm=a2, n=40" in T.build_message(tmp_path, TODAY, SCHED)


def test_token_not_in_argv_or_log(tmp_path, monkeypatch):
    argv, cfg = T.build_curl(SECRET, "42", 'hi "x"\nline')
    assert SECRET not in " ".join(argv) and "42" not in " ".join(argv) and "-K" in argv
    assert SECRET in cfg and "\\n" in cfg
    calls = []

    class R:
        stdout, returncode = '{"ok": true}', 0

    monkeypatch.setattr(T, "secret", lambda n: SECRET if "token" in n else "42")
    monkeypatch.setattr(T.subprocess, "run", lambda a, **k: (calls.append((a, k)), R())[1])
    assert T.send(tmp_path, TODAY, "hello") is True
    assert SECRET not in " ".join(calls[0][0])
    logs = "".join(p.read_text() for p in (tmp_path / "logs").glob("*.log"))
    assert SECRET not in logs and "ok=true" in logs


NOW = dt.datetime(2026, 11, 21, 9, 0, tzinfo=dt.timezone(dt.timedelta(hours=3)))


def asr_report(**over):
    r = {"date": "2026-11-20", "generated_at": "2026-11-20T23:40:00+03:00", "status": "ok", "note": "",
         "dictations": {"n": 12, "minutes": 7.25},
         "link": {"rate": 0.833, "event": 10, "orphan": 2, "missing_audio": 1},
         "gold": {"verified": 30, "heldout": 10, "to_verify": 4},
         "splitter": {"candidates": 9, "accepted": 3, "cumulative_accepted": 41, "trigger_n": 150, "labels": 6, "precision": 0.9},
         "vocab": {"size": 88, "added": 2, "removed": 1},
         "champion": "qwen3-asr-base", "last_gate": {"date": "2026-11-19", "decision": "reject", "failing": ["personal_wer", "heldout"]},
         "wer": {"personal": 0.123, "general": 0.045, "n_personal": 30},
         "purge": {"mac": 3, "pc": 5}}
    r.update(over)
    return r


def put_asr(root, r):
    p = root / "asr/reports/latest.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(r))


def test_asr_present(tmp_path):
    put_asr(tmp_path, asr_report())
    lines = T.asr_lines(tmp_path, NOW)
    m = "\n".join(lines)
    assert "ASR 2026-11-20 (ok): dictations 12 (7.2 min)" in m or "dictations 12 (7.3 min)" in m
    assert "link 83% (event 10, orphan 2, no audio 1)" in m
    assert "accepted 41/150 cumulative (+3 new" in m and "gold verified 30, to verify 4" in m
    assert "Vocab 88 (+2/-1)" in m
    assert "champion qwen3-asr-base; last gate 2026-11-19 reject (failing: personal_wer,heldout)" in m
    assert "WER personal 12.3% (n=30), general 4.5%" in m
    assert "Purge mac 3, pc 5" in m
    assert len(lines) == 6
    assert "ASR 2026-11-20" in T.build_message(tmp_path, TODAY, SCHED, now=NOW)


def test_asr_missing(tmp_path):
    assert T.asr_lines(tmp_path, NOW) == ["ASR: no report"]
    assert T.build_message(tmp_path, TODAY, SCHED, now=NOW).splitlines()[-1] == "ASR: no report"


def test_asr_stale_and_bad(tmp_path):
    put_asr(tmp_path, asr_report(generated_at="2026-11-19T20:00:00+03:00"))
    assert T.asr_lines(tmp_path, NOW) == ["ASR: no report"]
    put_asr(tmp_path, asr_report(generated_at="2026-11-19T22:00:00+03:00"))
    assert T.asr_lines(tmp_path, NOW)[0].startswith("ASR 2026-11-20")
    (tmp_path / "asr/reports/latest.json").write_text("{not json")
    assert T.asr_lines(tmp_path, NOW) == ["ASR: no report"]


def test_asr_nulls_and_skipped(tmp_path):
    put_asr(tmp_path, asr_report(
        status="skipped", note="PC off, nothing to do", champion=None,
        link={"rate": None, "event": 0, "orphan": 0, "missing_audio": 0},
        splitter={"candidates": 0, "accepted": 0, "cumulative_accepted": 0, "trigger_n": 150, "labels": 0, "precision": None},
        last_gate={"date": None, "decision": None, "failing": []},
        wer={"personal": None, "general": None, "n_personal": 0}, purge={"mac": None, "pc": None}))
    m = "\n".join(T.asr_lines(tmp_path, NOW))
    assert "link -" in m and "precision -" in m and "champion -;" in m and "last gate - - (failing: none)" in m
    assert "WER personal - (n=0), general -" in m and "Purge mac -, pc -" in m
    assert "ASR note: PC off, nothing to do" in m
    assert "None" not in m


def test_asr_no_text_leak(tmp_path):
    put_asr(tmp_path, asr_report(transcripts=["SECRET-TEXT"], note=""))
    assert "SECRET-TEXT" not in T.build_message(tmp_path, TODAY, SCHED, now=NOW)
