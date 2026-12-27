import json
import sys
import types
from pathlib import Path

import pytest

EVAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EVAL))
sys.path.insert(0, str(EVAL.parent / "board"))
import aa as A  # noqa: E402
import baseline as K  # noqa: E402
import cheap as C  # noqa: E402

try:
    import stats  # noqa: F401
    HAVE_STATS = True
except Exception:
    HAVE_STATS = False
needs_stats = pytest.mark.skipif(not HAVE_STATS, reason="V1 stats not importable")


@needs_stats
def test_gap_row_mde_is_max_of_gap_and_ci():
    a = [0.0, 1.0] * 10
    b = [1.0, 1.0] * 10
    blocks = [f"s{i // 4}" for i in range(20)]
    r = A.gap_row(a, b, blocks, n=300)
    assert r["gap"] == pytest.approx(0.5)
    assert r["mde"] == pytest.approx(max(r["gap"], r["ci_half"]))
    assert r["n_blocks"] == 5


def test_seeded_train_patches_and_restores():
    seen = {}

    def strict(cls, required, **k):
        seen["seed"] = k.get("seed")
        return k

    def shuffled(rows, seed=7):
        seen["shuf"] = seed
        return rows

    def train(**kw):
        T.pick_strict(None, [], seed=7)
        T.shuffled([1, 2, 3], 7)
        return {"ok": 1}

    T = types.SimpleNamespace(pick_strict=strict, shuffled=shuffled, train=train)
    assert A.seeded_train(2, T) == {"ok": 1}
    assert seen == {"seed": 2, "shuf": 2}
    assert T.pick_strict is strict and T.shuffled is shuffled


@needs_stats
def test_run_rw_with_fakes_and_resume(tmp_path, monkeypatch):
    items = K.load_json(K.SETS / "rw_gate.json")["items"]
    calls = {"train": 0, "gen": 0}

    def train_fn(seed, out, data, steps, dl):
        calls["train"] += 1
        return {"adapter": str(out), "rows": 10, "steps_done": 3, "train_loss": 1.0, "sec": 1.0, "id": f"x{seed}"}

    def gen_fn(adapters, its, dl):
        calls["gen"] += 1
        return {1: [it["src"] for it in its], 2: [it["src"] if i % 3 else it["src"] + " ok" for i, it in enumerate(its)]}

    monkeypatch.setattr(A, "RESAMPLES", 200)
    r = A.run_rw(None, None, None, ck_dir=tmp_path, train_fn=train_fn, gen_fn=gen_fn)
    assert calls == {"train": 2, "gen": 1} and r["metrics"]["n_items"] == len(items)
    assert r["metrics"]["guard_fail_rate"]["mde"] >= r["metrics"]["guard_fail_rate"]["gap"]
    A.run_rw(None, None, None, ck_dir=tmp_path, train_fn=train_fn, gen_fn=gen_fn)
    assert calls == {"train": 2, "gen": 1}


def test_run_rw_stops_at_deadline(tmp_path):
    import datetime as dt
    past = K.now() - dt.timedelta(minutes=1)
    with pytest.raises(K.Deadline):
        A.run_rw(past, None, None, ck_dir=tmp_path, train_fn=lambda *a: {}, gen_fn=lambda *a: {})


def test_asr_aa_pending_without_gold(monkeypatch):
    monkeypatch.setattr(K, "gold_items", lambda limit: [])
    assert A.run_asr()["status"] == "pending"


def _items(n):
    return [{"id": f"i{k}", "src": "we went to the shop yesterday", "session": "s", "old_out": ""} for k in range(n)]


def test_fewshot_pick_needs_guard_pass_and_change():
    it = {"id": "a", "src": "yesterday we try to fix it but it still not work", "session": "s",
          "old_out": "yesterday we tried to fix it, but it still doesn't work"}
    bad = {"id": "b", "src": "the question is hard here", "session": "s", "old_out": "the query is difficult regarding this"}
    same = {"id": "c", "src": "we went to the shop yesterday", "session": "s", "old_out": "we went to the shop yesterday"}
    ex = C.fewshot_pick([it, bad, same], "salt")
    assert [e["id"] for e in ex] == ["a"] and ex[0]["source"] == "old_out"
    ex2 = C.fewshot_pick([{**it, "old_out": ""}], "salt", {"a": {"out": it["old_out"]}})
    assert ex2[0]["source"] == "baseline"


def test_r0_prompt_keeps_closing_line_and_adds_examples():
    p = "intro\nExamples:\nNEW: x\nOutput: y\nOutput only the corrected words."
    out = C.r0_prompt(p, [{"src": "aa bb cc dd", "out": "aa bb cc dd."}])
    assert out.endswith("Output only the corrected words.") and "NEW: aa bb cc dd\nOutput: aa bb cc dd." in out


def test_stage_r0_pending_when_no_examples(tmp_path, monkeypatch):
    monkeypatch.setattr(K, "load_json", lambda p: {"items": _items(10)})
    monkeypatch.setattr(K, "load_salt", lambda: "salt")
    r = C.stage_r0(1, None, None, tmp_path, call=lambda *a: ("x", 1.0, 1.0))
    assert r["status"] == "pending"


def test_stage_a0_passes_context(tmp_path, monkeypatch):
    np = pytest.importorskip("numpy")
    try:
        K.asrlab()
    except ImportError:
        pytest.skip("asrlab not importable")
    monkeypatch.setattr(C, "vocab_context", lambda k=20: "Kubernetes, Grafana")
    seen = []

    def call(wav, context=None, **kw):
        seen.append(context)
        return "hello world", 0.5

    r = C.stage_a0(5, 2, None, tmp_path, call=call, load=lambda p: np.zeros(16000, dtype="float32"), root=Path("/x"))
    assert "Kubernetes, Grafana" in seen and None in seen
    assert set(r["sets"]) == {"noreg_voxpopuli", "noreg_earnings22", "probe_en_dictation"}


def test_t0_pending_without_states(tmp_path):
    r = C.stage_t0(1, None, None, tmp_path, states_dir=tmp_path / "none")
    assert r["status"] == "pending" and "0 of 10" in r["why"]


def test_mini_board_renders():
    import mini_board as M
    base = {"updated": "x", "day0": {"rewriter": {"guard_fail_rate": 0.1, "n": 5}, "asr": {}, "tts": {}}, "cheap": {}}
    html = M.build(base, {"rewriter": {"metrics": {"guard_fail_rate": {"mde": 0.07}}}})
    assert "guard fail rate" in html and "0.1" in html and "0.07" in html
