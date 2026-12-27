import pytest

from asrlab import splitter as S, vocab as V
from conftest import wjsonl


def test_terms():
    t = V.terms_in("Open Hammerspoon and the mlx-audio server. The GPU on the RTX4090 runs ComfyUI, continious.")
    assert {"Hammerspoon", "mlx-audio", "RTX4090", "ComfyUI", "continious"} <= set(t)
    assert "Open" not in t and "The" not in t and "server" not in t and "GPU" not in t
    assert V.looks_like_typo("continious") and not V.looks_like_typo("hammerspoon")


def test_build_rank_and_gold():
    prompts = [{"text": "use Hammerspoon with Orca", "ts": "2026-11-20T10:00:00Z"}] * 3 + \
              [{"text": "old Zebraqx thing", "ts": "2026-01-01T10:00:00Z"}] * 3
    gold = {"k": {"status": "corrected", "stt_raw": "open cloud code now", "gold": "open Claude Code now",
                  "verified_at": "2026-11-20T11:00:00+03:00"}}
    v = V.build(prompts, gold)
    names = [t["term"] for t in v["terms"]]
    assert names.index("Hammerspoon") < names.index("Zebraqx")
    assert v["mishear"][0] == {"heard": "cloud code", "meant": "Claude Code", "n": 1}
    assert V.context_string(v, 2, "alpha") == ", ".join(sorted(names[:2], key=str.lower))


def test_spans_classes():
    sp = S.spans_for("open the hammer spoon config and uh check it", "Open the Hammerspoon config and check it, please.")
    assert [s["align"] for s in sp] == ["candidate", "normalisation", "style"]
    long = S.spans_for("a b c d e f g", "a totally different long rewrite of everything g")
    assert long[0]["align"] == "style"
    assert S.apply_span("open the hammer spoon config", sp[0]) == "open the Hammerspoon config"


def test_phonetic():
    assert S.phon_dist("hammer spoon", "Hammerspoon") < 0.1
    assert S.phon_dist("please", "kindly") > 0.8
    assert S.phon_dist("cloud", "Claude") <= S.TAU < S.phon_dist("graduate", "grotto")
    assert S.sound_key("phone") == S.sound_key("fone")


@pytest.mark.parametrize("sp,core,label", [
    ({"align": "style"}, "style", "style"),
    ({"align": "candidate", "phon": 0.9}, "style", "style"),
    ({"align": "candidate", "phon": 0.1}, "uncertain", "uncertain"),
    ({"align": "candidate", "phon": 0.1, "delta_ll": -0.5, "cross_day": True}, "asr_error", "asr_error"),
    ({"align": "candidate", "phon": 0.1, "delta_ll": -0.5}, "asr_error", "uncertain"),
    ({"align": "candidate", "phon": 0.1, "delta_ll": -9, "vote": False}, "style", "style"),
    ({"align": "candidate", "phon": 0.1, "delta_ll": -9, "vote": True, "self_fix": True}, "asr_error", "asr_error"),
])
def test_rule_a(sp, core, label):
    assert S.rule_a(sp) == {"core": core, "label": label}


def test_cross_day():
    sp = [{"align": "candidate", "heard": "cloud code", "meant": "Claude Code", "ts": d} for d in ("2026-11-20T1", "2026-11-21T1")]
    sp.append({"align": "candidate", "heard": "x", "meant": "y", "ts": "2026-11-20T1"})
    S.cross_day(sp)
    assert [s["cross_day"] for s in sp] == [True, True, False]


def test_calibrate_rule_a_and_b():
    spans, labels = [], {}
    for i in range(60):
        err = i % 2 == 0
        spans.append({"span_id": str(i), "align": "candidate", "heard": "a b", "meant": "c",
                      "phon": 0.1 if err else 0.6, "delta_ll": -0.5 if err else -6.0, "vote": err})
        labels[str(i)] = "E" if err else "S"
    labels["1"] = "E"
    c = S.calibrate(spans, labels)
    assert c["rule_a"]["precision"] == 1.0 and c["rule_a"]["recall"] == pytest.approx(30 / 31) and c["rule_a"]["pass"]
    assert c["rule_a"]["wilson_lo"] > 0.85
    assert "rule_b" in c and c["rule_b"]["recall"] >= c["rule_a"]["recall"]


def test_splitter_run(root):
    wjsonl(root / "data/events.jsonl", [
        {"id": "e1", "ts": "2026-11-20T10:00:00+03:00", "source": "stt", "decision": "approve",
         "stt_raw": "open cloud code and check it", "final_text": "Open Claude Code and check it, please.",
         "stt_audio_ref": "audio/2026-11-20/e1.opus"},
        {"id": "e2", "ts": "2026-11-21T10:00:00+03:00", "source": "stt", "decision": "approve",
         "stt_raw": "start cloud code", "final_text": "Start Claude Code.", "stt_audio_ref": "audio/2026-11-21/e2.opus"},
        {"id": "e3", "ts": "2026-11-21T11:00:00+03:00", "source": "stt", "decision": "deny",
         "stt_raw": "x", "final_text": "y", "stt_audio_ref": "audio/2026-11-21/e3.opus"}])
    for d, e in (("2026-11-20", "e1"), ("2026-11-21", "e2")):
        p = root / f"data/audio/{d}/{e}.opus"; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b"x")
    sp = S.run(root, acoustic=lambda ap, raw, fixed: -0.3, voter=lambda ap: "Open Claude Code and check it")
    cand = [s for s in sp if s["align"] == "candidate"]
    assert len(cand) == 2 and all(s["cross_day"] for s in cand)
    assert all(s["rule_a_label"] == "asr_error" for s in cand)
    assert {s["key"] for s in sp} == {"e1", "e2"}
