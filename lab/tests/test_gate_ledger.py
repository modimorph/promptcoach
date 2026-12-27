import itertools
import random

import pytest

from coachlab import gate as G
from coachlab.ledger import Ledger

TRUST = {"writer": {"n": 30, "agree": 0.9, "n_period": 30, "agree_period": 0.9}}
GCFG = {"min_golden": 30, "max_guard_fail_rate": 0.05, "emb_min": 0.8, "nli_min": 0.5, "keep_max_edit": 0.05,
        "min_heldout_labels": 30, "approval_tol": 0.0, "judge_win_lb": 0.5, "max_len_ratio": 1.1, "bootstrap": 500, "seed": 7}


class Stub:
    def __init__(self, bias=None):
        self.bias, self.judge_calls = bias, 0

    def meaning(self, a, b):
        bad = "DRIFT" in b
        return {"emb": 0.3 if bad else 0.95, "nli_fwd": 0.1 if bad else 0.9, "nli_bwd": 0.1 if bad else 0.9}

    def judge(self, inp, a, b):
        self.judge_calls += 1
        if self.bias:
            return self.bias
        sa, sb = a.count("bad"), b.count("bad")
        return "A" if sa < sb else "B" if sb < sa else "tie"


def golden(n_rw=40, n_keep=10, champ="pls fix bad build {i}", chall="Please fix build {i}."):
    g = [{"gid": f"r{i}", "kind": "rewrite", "input": f"pls fix bad build {i}", "champ_out": champ.format(i=i), "chall_out": chall.format(i=i)} for i in range(n_rw)]
    g += [{"gid": f"k{i}", "kind": "keep", "input": f"Please deploy service {i} now.", "champ_out": f"Please deploy service {i} now.", "chall_out": f"Please deploy service {i} now."} for i in range(n_keep)]
    return g


def heldout(n=60, chall_better=True, seed=1):
    rng = random.Random(seed)
    out = []
    for i in range(n):
        y = i % 2
        good = y + rng.gauss(0, 0.3)
        noise = rng.gauss(0, 1)
        out.append({"id": f"h{i}", "label": y, "champ_score": noise, "chall_score": good if chall_better else -good})
    return out


def ev(g, h, sc, cfg=GCFG, **k):
    k.setdefault("calib", TRUST)
    return G.evaluate(g, h, sc, cfg, **k)


def test_auc_matches_brute_force():
    rng = random.Random(3)
    for _ in range(20):
        s = [rng.choice([0.1, 0.2, 0.3, rng.random()]) for _ in range(30)]
        y = [rng.randint(0, 1) for _ in range(30)]
        pos = [a for a, b in zip(s, y) if b]
        neg = [a for a, b in zip(s, y) if not b]
        if not pos or not neg:
            continue
        brute = sum((p > q) + 0.5 * (p == q) for p, q in itertools.product(pos, neg)) / (len(pos) * len(neg))
        assert G.auc(s, y) == pytest.approx(brute)
    assert G.auc([1, 2], [1, 1]) is None


def test_better_challenger_promotes():
    r = ev(golden(), heldout(), Stub(), GCFG)
    assert r.decision == "promote", r.gates
    assert r.gates["quality"]["judges"]["writer"]["wins"] == 40 and r.gates["approval"]["pass"]


def test_worse_challenger_rejected_by_judge():
    r = ev(golden(champ="Please fix build {i}.", chall="pls fix bad build {i}"), heldout(), Stub(), GCFG)
    assert r.decision == "reject" and "quality" in r.failing


def test_position_biased_judge_cannot_promote():
    s = Stub(bias="A")
    r = ev(golden(), [], s, GCFG)
    assert r.gates["quality"]["judges"]["writer"]["ties"] == 40 and "quality" in r.failing and s.judge_calls == 80


def test_meaning_drift_rejected_even_if_judge_likes_it():
    r = ev(golden(chall="Please DRIFT {i}."), [], Stub(), GCFG)
    assert "meaning_guard" in r.failing


def test_over_50pct_word_change_fails_guard_even_with_good_scores():
    ok, d = G.meaning_ok("pls fix the build on pc now", "kindly repair compilation for windows machine immediately", Stub(), GCFG)
    assert not ok and d["edit"] > 0.5


def test_keep_items_touched_rejected():
    g = golden()
    for it in g:
        if it["kind"] == "keep":
            it["chall_out"] = it["input"].replace("Please deploy", "Kindly go and deploy the")
    r = ev(g, [], Stub(), GCFG)
    assert "keep_items" in r.failing


def test_length_gate():
    r = ev(golden(chall="Please fix build {i}. Also please make sure that everything else is fine too."), [], Stub(), GCFG)
    assert "length" in r.failing


def test_approval_gate_blocks_worse_and_skips_small():
    r = ev(golden(), heldout(chall_better=False), Stub(), GCFG)
    assert "approval" in r.failing
    r2 = ev(golden(), heldout(n=10, chall_better=False), Stub(), GCFG)
    assert r2.gates["approval"]["status"] == "insufficient_data" and r2.decision == "promote"


def test_small_golden_rejected():
    r = ev(golden(n_rw=5, n_keep=2), [], Stub(), GCFG)
    assert "golden_size" in r.failing


def test_grpo_entry():
    assert G.grpo_entry(500, 0.75)[0]
    ok, why = G.grpo_entry(120, None)
    assert not ok and len(why) == 2


def test_ledger_reject_reminds_then_promote_closes(tmp_path):
    L = Ledger(tmp_path)
    assert L.champion()["id"] == "base"
    e1 = L.record("p1", "sft", {"id": "lora-p1-sft-aaaaaa"}, "reject", {"judge": {"pass": False}}, ["judge"])
    assert [e["id"] for e in L.open_reminders()] == [e1["id"]] and L.champion()["id"] == "base"
    e2 = L.record("p2", "kto", {"id": "lora-p2-kto-bbbbbb", "adapter": "/a/b"}, "promote", {}, [], addresses=[e1["id"]])
    assert L.open_reminders() == [] and L.champion()["id"] == "lora-p2-kto-bbbbbb"
    assert L.champion()["history"][0]["id"] == "base"
    assert L.decided("p2")["id"] == e2["id"] and L.decided("p9") is None
    prev = L.rollback()
    assert prev["id"] == "base" and L.champion()["id"] == "base" and L.entries()[-1]["type"] == "rollback"
    with pytest.raises(RuntimeError):
        L.rollback()


def test_ledger_error_is_a_reminder_until_closed(tmp_path):
    L = Ledger(tmp_path)
    e = L.record("p3", "dpo", {"id": "lora-p3-dpo-cccccc"}, "error", {}, ["train"], note="OOM")
    assert L.open_reminders()[0]["id"] == e["id"]
    L.close([e["id"]], "fixed batch size")
    assert L.open_reminders() == []


def test_length_gate_allows_natural_growth_of_terse_input():
    inp = "pls check why import on server is fail tonight and tell me what i need fix in config {i}"
    out = "Please check why the import on the server failed tonight, and tell me what I need to fix in the config {i}."
    g = [{"gid": f"r{i}", "kind": "rewrite", "input": inp.format(i=i), "champ_out": inp.format(i=i), "chall_out": out.format(i=i)} for i in range(40)]
    r = ev(g, [], Stub(), GCFG)
    assert r.gates["length"]["pass"] and r.gates["length"]["value"] > 1.1


def test_rl_arm_needs_label_based_approval_gate():
    r = ev(golden(), heldout(n=10), Stub(), GCFG, arm="kto")
    assert "approval" in r.failing and r.gates["approval"]["required"]
    assert ev(golden(), heldout(n=10), Stub(), GCFG, arm="sft").decision == "promote"
    assert ev(golden(), heldout(n=60), Stub(), GCFG, arm="kto").decision == "promote"
