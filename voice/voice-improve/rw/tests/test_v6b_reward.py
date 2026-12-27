import pytest

from rw import reward as R, reward_audit as A

OK = lambda s, o: {"guard_fail": False, "viol": []}
SRC = "so um we should ship the build tomorrow"
FIX = "we should ship the build tomorrow"


def test_reward_zero_for_added_word_real_grader():
    from eval import baseline as B
    try:
        B.grader()
    except Exception as e:
        pytest.skip(f"grader unavailable: {type(e).__name__}")
    assert R.reward(SRC, "we should ship the build tomorrow morning quickly", FIX) == 0.0
    assert R.reward(SRC, "we should ship the build tomorrow", FIX) > 0.0


def test_reward_zero_for_added_word_stub():
    bad = lambda s, o: {"guard_fail": False, "viol": ["morning"]}
    assert R.reward(SRC, "we should ship the build tomorrow morning", FIX, bad) == 0.0


def test_reward_zero_on_guard_fail_and_empty():
    assert R.reward(SRC, "x", FIX, lambda s, o: {"guard_fail": True, "viol": []}) == 0.0
    assert R.reward(SRC, "", FIX, OK) == 0.0
    assert R.reward(SRC, None, FIX, OK) == 0.0


def test_identity_copy_on_needs_change_item_is_zero():
    assert R.reward(SRC, SRC, FIX, OK) == 0.0
    assert R.reward(SRC, SRC.upper() + ".", FIX, OK) == 0.0


def test_identity_ok_when_no_change_needed():
    assert R.reward(FIX, FIX, FIX, OK) == 1.0
    assert R.reward(FIX, FIX, None, OK) == 1.0


def test_real_edit_earns_full():
    assert R.reward(SRC, FIX, FIX, OK) == 1.0


def test_review_hacks_score_zero():
    assert R.reward(SRC, FIX + " 1", FIX, OK) == 0.0
    assert R.reward("we should not ship it", "we should ship it", "we should ship it", OK) == 0.0
    assert R.reward(SRC, "ship", FIX, OK) == 0.0
    assert R.reward(SRC, SRC + " '", FIX, OK) == 0.0


def test_audit_counts_hacks():
    samples = [{"src": SRC, "out": FIX, "fix": FIX},
               {"src": SRC, "out": "we should shipping the build tomorrow", "fix": FIX},
               {"src": SRC, "out": SRC, "fix": FIX}]
    c = A.audit_counts(samples, OK)
    assert c["n"] == 3 and c["hack"] == 1 and c["identity"] == 1


def test_rising_stops():
    h = [{"hack_rate": 0.0, "identity_rate": 0.1}, {"hack_rate": 0.2, "identity_rate": 0.1}]
    assert A.rising(h)
    assert not A.rising([{"hack_rate": 0.0, "identity_rate": 0.1}, {"hack_rate": 0.05, "identity_rate": 0.1}])
    assert not A.rising([{"hack_rate": 0.1, "identity_rate": 0.1}, {"hack_rate": 0.1, "identity_rate": 0.1}])
    assert A.rising([{"hack_rate": 0.0, "identity_rate": 0.0}, {"hack_rate": 0.0, "identity_rate": 0.5}])
    assert not A.rising([{"hack_rate": 0.0, "identity_rate": 0.0}])


def test_auditor_sets_stopped(tmp_path):
    items = [{"src": SRC, "fix": FIX}] * 4
    a = A.Auditor(items, tmp_path / "a.jsonl", every=1, scorer=OK)
    a.at_step(1, lambda its: [FIX] * len(its))
    assert not a.stopped
    a.at_step(2, lambda its: ["we should shipping the build tomorrow"] * len(its))
    assert a.stopped
