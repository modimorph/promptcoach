import random

import pytest

from eval import gate as G
from eval import stats as S


def _session_effect_set(seed=3, sessions=12, per=25):
    rng = random.Random(seed)
    a, b, blocks = [], [], []
    for s in range(sessions):
        eff = rng.gauss(0.0, 0.15)
        for _ in range(per):
            base = rng.random()
            a.append(base)
            b.append(base + eff + rng.gauss(0.0, 0.02))
            blocks.append(f"s{s}")
    return a, b, blocks


def test_block_ci_wider_than_utterance_ci_when_blocks_matter():
    a, b, blocks = _session_effect_set()
    d_blk, lo_blk, hi_blk = S.block_bootstrap(a, b, blocks, n=2000, seed=1)
    d_utt, lo_utt, hi_utt = S.block_bootstrap(a, b, list(range(len(a))), n=2000, seed=1)
    assert d_blk == pytest.approx(d_utt)
    w_blk, w_utt = hi_blk - lo_blk, hi_utt - lo_utt
    assert w_blk > 2 * w_utt, (w_blk, w_utt)


def test_block_bootstrap_ratio_and_rel():
    champ = [(2, 10), (1, 10), (3, 10), (2, 10)]
    chall = [(1, 10), (1, 10), (2, 10), (1, 10)]
    d, lo, hi = S.block_bootstrap(champ, chall, ["a", "a", "b", "b"], n=500, seed=2, rel=True)
    assert d == pytest.approx((5 / 40 - 8 / 40) / (8 / 40))
    assert lo <= d <= hi


def test_block_bootstrap_deterministic_and_needs_seed():
    a, b, blocks = _session_effect_set()
    assert S.block_bootstrap(a, b, blocks, n=300, seed=9) == S.block_bootstrap(a, b, blocks, n=300, seed=9)
    with pytest.raises(ValueError):
        S.block_bootstrap(a, b, blocks, n=300)


def test_mde_rule():
    assert S.mde(0.03, 0.05) == 0.05
    assert S.mde(-0.08, 0.05) == 0.08
    assert S.mde(0.0, 0.0) == 0.0
    with pytest.raises(ValueError):
        S.mde(None, 0.05)


def test_binom_one_sided_matches_plan_numbers():
    assert S.binom_one_sided(7, 10) == pytest.approx(0.171875)
    assert S.binom_one_sided(15, 20) == pytest.approx(0.020695, abs=1e-6)
    assert S.binom_one_sided(0, 10) == pytest.approx(1.0)


def test_textnorm_pin_matches_protocol_and_wer_counts():
    p = G.load_protocol()
    c = S.wer_counts(["Hello, two worlds"], ["hello 2 world"], p["textnorm"]["sha256"])
    assert c == [(1, 3)]
    with pytest.raises(RuntimeError):
        S.wer_counts(["a"], ["a"], "0" * 64)


def test_hash_bucket_deterministic_range():
    salt = G.load_protocol()["sets"]["salt"]
    v = [S.hash_bucket(f"id{i}", salt) for i in range(200)]
    assert v == [S.hash_bucket(f"id{i}", salt) for i in range(200)]
    assert all(0 <= x < 1 for x in v)
    assert S.hash_bucket("id1", salt) != S.hash_bucket("id1", salt + "x")


def test_percentile_nearest_rank():
    v = list(range(1, 11))
    assert S.percentile(v, 50) == 5 and S.percentile(v, 90) == 9 and S.percentile(v, 100) == 10
