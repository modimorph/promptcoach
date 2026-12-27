import json

import numpy as np
import pytest

from rw import common as C
from rw.cv import ab_sheet, build_vector as BV, pairs as P, score as S, sweep as SW

GATE = {"ids": {"g1"}, "hashes": {C.text_hash("gate input")}}


def test_real_pairs_filters_and_excludes_gate():
    rows = [{"id": "a", "input": "i go now", "accepted": "I go now.", "rejected": "I proceed now."},
            {"id": "b", "input": "x", "accepted": "same", "rejected": "same"},
            {"id": "g1", "input": "k", "accepted": "p", "rejected": "q"},
            {"id": "c", "input": "gate input", "accepted": "p", "rejected": "q"}]
    ps = P.exclude_gate(P.real_pairs(rows), GATE)
    assert [p["id"] for p in ps] == ["a"]


def test_build_tops_up_under_200_and_splits():
    real = [{"id": f"r{i}", "input": f"in {i}", "accepted": f"ok {i}", "rejected": f"formal {i}"} for i in range(30)]
    acc = [{"id": f"a{i}", "input": f"inp {i}", "accepted": f"acc {i}"} for i in range(40)]
    res = P.build(real, acc, lambda s: "utilise " + s, GATE)
    c = res["counts"]
    assert c["topped_up"] and c["real"] == 30 and c["base_formal"] == 40
    assert c["heldout"] == 20 and c["train"] == 50
    assert not ({p["id"] for p in res["train"]} & {p["id"] for p in res["heldout"]})


def test_build_no_topup_when_enough_real():
    real = [{"id": f"r{i}", "input": f"in {i}", "accepted": f"ok {i}", "rejected": f"formal {i}"} for i in range(210)]
    res = P.build(real, [], lambda s: s, GATE)
    assert not res["counts"]["topped_up"] and res["counts"]["base_formal"] == 0


def test_split_deterministic():
    ps = [{"id": str(i)} for i in range(50)]
    assert P.split(ps) == P.split(list(reversed(ps)))


def test_write_counts_only(tmp_path):
    res = P.build([{"id": "r", "input": "i", "accepted": "a", "rejected": "b"}], [], lambda s: s, GATE, heldout=0)
    assert P.write(res, tmp_path)["train"] == 1
    assert (tmp_path / "pairs_train.jsonl").exists()


def _acts(n=60, layers=4, d=16, seed=0, sign=1.0):
    rng = np.random.default_rng(seed)
    true = rng.normal(size=(layers, d))
    neg = rng.normal(size=(n, layers, d))
    pos = neg + sign * true + 0.1 * rng.normal(size=(n, layers, d))
    return pos, neg, true


def test_mean_diff_recovers_planted_direction():
    pos, neg, true = _acts()
    d = BV.mean_diff(pos, neg)
    cos = (d * true).sum(1) / (np.linalg.norm(d, axis=1) * np.linalg.norm(true, axis=1))
    assert (cos > 0.95).all()


def test_sign_check_right_and_wrong_sign():
    pos, neg, _ = _acts(seed=1)
    d = BV.mean_diff(pos[:40], neg[:40])
    assert BV.sign_check(d, pos[40:], neg[40:])["sign_ok"]
    assert not BV.sign_check(-d, pos[40:], neg[40:])["sign_ok"]


def test_rewrite_token_mask_and_pool():
    m = BV.rewrite_token_mask(3, 6)
    assert m == [False, False, False, True, True, True]
    h = np.zeros((2, 6, 4))
    h[:, 3:, :] = 5.0
    h[:, :3, :] = -100.0
    assert (BV.pool(h, m) == 5.0).all()
    with pytest.raises(ValueError):
        BV.pool(h, [False] * 6)


def test_mean_diff_bad_shapes():
    with pytest.raises(ValueError):
        BV.mean_diff(np.zeros((2, 3, 4)), np.zeros((3, 3, 4)))


def test_run_skips_export_on_wrong_sign(tmp_path):
    pos, neg, _ = _acts(seed=2)
    res = BV.run((neg[:40], pos[:40]), (pos[40:], neg[40:]), tmp_path / "v.gguf", "x")
    assert not res["sign"]["sign_ok"] and res["gguf"] is None and not (tmp_path / "v.gguf").exists()


def test_export_gguf_roundtrip(tmp_path):
    gguf = pytest.importorskip("gguf")
    d = np.random.default_rng(0).normal(size=(3, 8)).astype(np.float32)
    n = BV.export_gguf(d, tmp_path / "v.gguf", "qwen35")
    r = gguf.GGUFReader(str(tmp_path / "v.gguf"))
    assert n > 0 and [t.name for t in r.tensors] == ["direction.1", "direction.2", "direction.3"]
    assert np.allclose(r.tensors[1].data, d[1])


def test_ports_never_production():
    assert SW.free_port(probe=lambda p: False) not in SW.PROD_PORTS
    assert SW.free_port(candidates=[8087, 8097, 8150], probe=lambda p: False) == 8150
    with pytest.raises(RuntimeError):
        SW.free_port(candidates=[8087, 8097], probe=lambda p: False)
    with pytest.raises(ValueError):
        SW.server_cmd("llama-server", "b.gguf", "l.gguf", 8097)


def test_server_cmd_has_lora_and_vector():
    c = SW.server_cmd("srv", "b", "l", 8190, "v.gguf", 0.5)
    assert "--lora" in c and c[c.index("--control-vector-scaled") + 1:][:2] == ["v.gguf", "0.5"]
    assert "--control-vector-scaled" not in SW.server_cmd("srv", "b", "l", 8190)


def test_plan_has_all_scales_and_candidate_count():
    p = SW.plan("srv", "b", "l", "v", 8190)
    assert [x["arm"] for x in p] == ["lora+aa+prompt", "v0.25", "v0.5", "v1.0", "v1.5"]
    assert SW.candidates_on_gate(0) == 5 and SW.ARMS == ["lora", "aa", "v0.25", "v0.5", "v1.0", "v1.5", "prompt"]


def test_compare_outputs_load_together():
    assert SW.compare_outputs(["a", "b"], ["a", "c"])["ok"]
    assert not SW.compare_outputs(["a", "b"], ["a", "b"])["ok"]
    assert not SW.compare_outputs(["a", "b"], ["a", None])["ok"]


def test_latency_helpers():
    assert SW.per_token_ms([(100.0, 10), (50.0, 5)]) == 10.0 and SW.per_token_ms([]) is None
    assert SW.latency_change(10.0, 10.1) == pytest.approx(0.01) and SW.latency_change(None, 1) is None


def test_prompt_arm_system_and_run_arm(tmp_path):
    assert SW.PROMPT_LINE in SW.system_for("prompt", "base") and SW.system_for("lora", "base") == "base"
    seen = []

    def gen(it, call=None, system=None):
        seen.append(system)
        return {"out": None if it["id"] == "z" else "ok"}

    r = SW.run_arm("prompt", [{"id": "a"}, {"id": "z"}], 8190, tmp_path, "base", gen=gen)
    assert r["errors"] == 1 and all(SW.PROMPT_LINE in s for s in seen)
    assert len((tmp_path / "outputs_prompt.jsonl").read_text().splitlines()) == 2


def test_formal_swap_detection():
    f = S.formal_list()
    assert "utilize" in f
    assert S.formal_swaps("we use the tool", "we utilize the tool", f) == ["utilize"]
    assert S.formal_swaps("we utilize the tool", "we utilize the tool", f) == []


def test_own_keep_and_edit():
    assert S.own_word_keep("the cat sat down", "the cat sat down") == 1.0
    assert S.own_word_keep("the cat sat down", "a dog") < 0.5
    assert S.edit_distance(["a", "b"], ["a", "c"]) == 1
    assert S.edit_to_ref("a b c", "a b c") == 0 and S.edit_to_ref("x", "") is None


def test_perplexity_and_meaning():
    assert S.perplexity([("s", "o")], lambda s, o: (2.0, 2)) == pytest.approx(np.exp(1.0))
    assert S.perplexity([], lambda s, o: (1, 1)) is None
    r = S.meaning_kept([("a", "b"), ("c", "d")], lambda sy, us: "ok\nKEPT" if "INPUT: a" in us else "hmm\nCHANGED")
    assert r["rate"] == 0.5
    assert S.meaning_kept([("a", "b")], lambda *_: 1 / 0)["rate"] == 0.0


def _summ(swap, ppl=10.0, keep=0.9, mk=0.98, gf=0.0, fv=0.0):
    return {"n": 10, "n_out": 10, "formal_swap_rate": swap, "own_keep": keep, "edit_ref": 0.1, "ppl": ppl, "meaning_kept": mk,
            "guard_fail_rate": gf, "fidelity_viol_rate": fv}


def test_pass_rule_boundaries():
    base = _summ(0.30)
    assert S.pass_rule(base, _summ(0.20), 0.6)["passed"]
    assert not S.pass_rule(base, _summ(0.21), 0.6)["passed"]
    assert "ppl" in S.pass_rule(base, _summ(0.1, ppl=11.1), 0.6)["why"]
    assert S.pass_rule(base, _summ(0.1, ppl=10.9), 0.6)["passed"]
    assert "meaning" in S.pass_rule(base, _summ(0.1, mk=0.96), 0.6)["why"]
    assert "own_keep" in S.pass_rule(base, _summ(0.1, keep=0.8), 0.6)["why"]
    assert "guard/fidelity" in S.pass_rule(base, _summ(0.1, gf=0.1), 0.6)["why"]
    assert "ab<=0.5" in S.pass_rule(base, _summ(0.1), 0.5)["why"]
    p = S.pass_rule(base, _summ(0.1), None)
    assert p["auto_ok"] and not p["passed"] and "ab pending" in p["why"]
    assert not S.pass_rule(_summ(0.0), _summ(0.0), 0.9)["passed"]


def test_verdict_cases():
    arms = {"lora": _summ(0.3), "aa": _summ(0.3), "v0.25": _summ(0.3), "v0.5": _summ(0.15), "v1.0": _summ(0.1, ppl=20),
            "v1.5": _summ(0.05, ppl=30), "prompt": _summ(0.29)}
    assert S.verdict(arms, {"v0.5": 0.7})["verdict"].startswith("PASS at")
    assert S.verdict(arms, {})["verdict"].startswith("PENDING")
    assert S.verdict(arms, {"v0.5": 0.4})["verdict"] == "FAIL"
    arms["prompt"] = _summ(0.1)
    assert S.verdict(arms, {})["verdict"].startswith("FAIL: prompt-only")
    assert "prompt wins" in S.verdict(arms, {"v0.5": 0.7})["verdict"]


def test_swap_ci_and_table():
    base = [{"id": str(i), "session": i % 5, "has_out": True, "swap": i % 2 == 0} for i in range(40)]
    arm = [{"id": str(i), "session": i % 5, "has_out": True, "swap": i % 10 == 0} for i in range(40)]
    d, lo, hi = S.swap_ci(base, arm)
    assert d == pytest.approx(-0.8) and lo <= d <= hi
    assert S.swap_ci([{**r, "swap": False} for r in base], arm) is None
    t = S.arm_table({"lora": _summ(0.3), "v0.5": _summ(None)})
    assert t.count("\n") == 3 and "| lora | 10/10 | 0.300" in t
    assert S.results_line("2026-11-27", "R5-scale0.5", "n/a", "m", "KEEP").count("|") == 9


def test_score_arm_end_to_end():
    items = [{"id": "a", "src": "we use the tool every day", "session": "s1"}, {"id": "b", "src": "i need some help now", "session": "s2"}]
    res = S.score_arm(items, {"a": "we utilize the tool every day", "b": None}, S.formal_list(), refs={"a": "we use the tool every day"},
                      nll_fn=lambda s, o: (1.0, 1), ask=lambda sy, us: "KEPT")
    s = res["summary"]
    assert s["n"] == 2 and s["n_out"] == 1 and s["formal_swap_rate"] == 1.0 and s["guard_fail_rate"] >= 0.5
    assert s["edit_ref"] > 0 and s["ppl"] == pytest.approx(np.e)
    assert S.thin(items, min_items=30)["thin"] and S.thin(items, min_items=1)["eligible"] >= 1


def test_ab_sheet_pairs_and_build(tmp_path):
    items = [{"id": f"i{k}", "src": f"src {k}"} for k in range(40)]
    champ = {it["id"]: f"champ {it['id']}" for it in items}
    chall = {it["id"]: (champ[it["id"]] if it["id"] == "i3" else f"chall {it['id']}") for it in items}
    ps = ab_sheet.pick_pairs(items, champ, chall)
    assert len(ps) == 30 and "i3" not in {p["key"] for p in ps}
    assert ab_sheet.pick_pairs(items, champ, chall) == ps
    pytest.importorskip("tomllib", reason="coachlab needs Python 3.11+ (the Mac default python3 is 3.10)")
    r = ab_sheet.build(items, champ, chall, tmp_path / "sheet", "cv-test")
    assert r["n"] == 30 and r["path"].endswith("sheet.html")
    shown = (tmp_path / "sheet" / "sheet.html").read_text()
    assert "src_y" not in shown and "vector" not in shown.split("const ID")[1]
    assert ab_sheet.build(items, champ, champ, tmp_path / "s2", "x")["n"] == 0
