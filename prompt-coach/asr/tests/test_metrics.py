import pytest

from asrlab import metrics as M
from asrlab.align import diff_spans, edit_counts
from asrlab.textnorm import norm_words


def test_norm():
    assert norm_words("Um, open the Mlx-Audio config! Two files.") == ["open", "the", "mlx", "audio", "config", "2", "files"]
    assert norm_words("don’t") == ["don't"]


def test_wer_known():
    assert M.wer(["the cat sat"], ["the cat sat"]) == 0
    assert M.wer(["the cat sat"], ["the bat sat on"]) == pytest.approx(2 / 3)
    assert M.wer(["a b c d", "e f"], ["a c d", "e f g"]) == pytest.approx(2 / 6)
    assert M.cer(["abc"], ["abd"]) == pytest.approx(1 / 3)


def test_jiwer_agrees():
    jiwer = pytest.importorskip("jiwer")
    refs = ["open the hammerspoon config", "check why the build fails today"]
    hyps = ["open the hammer spoon config", "check why build fails to day"]
    assert M.wer(refs, hyps) == pytest.approx(jiwer.wer(refs, hyps))


def test_edit_counts_and_spans():
    c = edit_counts("a b c".split(), "a x c d".split())
    assert (c["sub"], c["ins"], c["del"]) == (1, 1, 0)
    sp = diff_spans("open the hammer spoon config".split(), "open the Hammerspoon config".split(), key=str.lower)
    assert len(sp) == 1 and sp[0].a == ["hammer", "spoon"] and sp[0].b == ["Hammerspoon"] and sp[0].a_start == 2


def test_entity_scores():
    s = M.entity_scores(["use Hammerspoon now", "nothing here"], ["use hammer spoon now", "nothing Hammerspoon here"],
                        ["Hammerspoon"])
    assert s["recall"] == 0.0 and s["n_entities"] == 1 and s["false_alarms"] == 1


def test_bootstrap_and_wilson():
    refs = [f"word{i} a b c" for i in range(40)]
    worse = [f"x a b c" for i in range(40)]
    better = refs
    b = M.paired_bootstrap(refs, worse, better, n=500)
    assert b["delta"] == pytest.approx(0.25) and b["lo"] > 0
    lo, hi = M.wilson(90, 100)
    assert 0.82 < lo < 0.84 and 0.94 < hi < 0.96
    assert M.wilson(0, 0) == (None, None)
