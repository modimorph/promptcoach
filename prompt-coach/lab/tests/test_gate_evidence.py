import http.server
import json
import random
import sys
import threading

import pytest

from coachlab import evidence as EV
from coachlab import gate as G
from coachlab import grammar as GR
from coachlab import labels as LB
from coachlab import scorers as SC
from coachlab.harvest import read_jsonl
from test_gate_ledger import GCFG, Stub, golden, heldout

CFG = {**GCFG, "teacher_family": "qwen", "min_calib_items": 20, "min_judge_agreement": 0.7, "human_decides_at": 30, "min_human_ab": 10}
CAL = {"n": 30, "agree": 0.9, "n_period": 0, "agree_period": None}


def panel(*specs):
    return {n: {"family": f, "fn": j.judge} for n, f, j in specs}


class Fixed:
    def __init__(self, v):
        self.v = v

    def judge(self, inp, a, b):
        return self.v


class ByPos:
    def judge(self, inp, a, b):
        return "B" if "Please" in b else "A" if "Please" in a else "tie"


def test_teacher_judge_alone_never_promotes():
    r = G.evaluate(golden(), [], Stub(), CFG, judges=panel(("writer", "qwen", Stub())))
    assert r.gates["quality"]["judges"]["writer"]["wins"] == 40
    assert r.decision == "reject" and r.failing == ["quality"] and r.gates["quality"]["source"] == "none"


def test_teacher_judge_calibrated_on_seed_only_stays_untrusted():
    r = G.evaluate(golden(), [], Stub(), CFG, judges=panel(("writer", "qwen", Stub())), calib={"writer": CAL})
    j = r.gates["quality"]["judges"]["writer"]
    assert not j["trusted"] and "lab-model pairs" in j["why"] and r.decision == "reject"
    cal = {**CAL, "n_period": 25, "agree_period": 0.8}
    assert G.evaluate(golden(), [], Stub(), CFG, judges=panel(("writer", "qwen", Stub())), calib={"writer": cal}).decision == "promote"


def test_cross_family_judge_needs_calibration_and_agreement():
    jp = panel(("writer", "qwen", Stub()), ("gemma", "gemma", Stub()))
    assert G.evaluate(golden(), [], Stub(), CFG, judges=jp).decision == "reject"
    r = G.evaluate(golden(), [], Stub(), CFG, judges=jp, calib={"gemma": CAL})
    assert r.decision == "promote" and r.gates["quality"]["source"] == "calibrated_judge:gemma"
    low = {**CAL, "agree": 0.6}
    assert G.evaluate(golden(), [], Stub(), CFG, judges=jp, calib={"gemma": low}).decision == "reject"


def test_ppi_removes_judge_bias():
    rng = random.Random(1)
    f_all = [1.0] * 200
    y = [float(rng.random() < 0.5) for _ in range(40)]
    r = EV.ppi_mean(f_all, [1.0] * 40, y, 1000, 3)
    assert r["point"] == pytest.approx(sum(y) / 40) and r["point"] < 0.8 and r["ub95"] < 1.0
    assert EV.ppi_mean(None, None, y, 500, 3)["method"] == "human_mean"
    half = EV.ppi_mean([0.5] * 10 + [1.0] * 10, [1.0] * 10, [0.0] * 10, 500, 3, rect_scale=0.5)
    assert half["point"] == pytest.approx(0.75 - 0.5)


def test_ppi_coverage():
    hits, truth = 0, 0.6
    for s in range(120):
        rng = random.Random(s)
        y_all = [float(rng.random() < truth) for _ in range(120)]
        f_all = [v if rng.random() < 0.75 else 1 - v for v in y_all]
        idx = rng.sample(range(120), 30)
        r = EV.ppi_mean(f_all, [f_all[i] for i in idx], [y_all[i] for i in idx], 400, s)
        hits += r["lb95"] <= truth <= r["ub95"]
    assert hits / 120 >= 0.85


def gids(g):
    return [it["gid"] for it in g if it["kind"] == "rewrite"]


def test_enough_human_labels_decide_against_the_judge():
    g = golden()
    jp = panel(("writer", "qwen", Stub()))
    worse = {k: 0.0 for k in gids(g)[:30]}
    r = G.evaluate(g, [], Stub(), CFG, judges=jp, human=worse)
    assert r.decision == "reject" and "human_ab" in r.failing and r.gates["quality"]["source"].startswith("human:ab")
    better = {k: 1.0 for k in gids(g)[:30]}
    r2 = G.evaluate(golden(champ="Please fix build {i}.", chall="pls fix bad build {i}"), [], Stub(), CFG, judges=jp, human=better)
    assert r2.gates["quality"]["pass"] and r2.gates["quality"]["judges"]["writer"]["losses"] == 40


def test_few_human_labels_only_veto():
    g = golden()
    r = G.evaluate(g, [], Stub(), CFG, judges=panel(("writer", "qwen", Stub())), human={k: 0.0 for k in gids(g)[:12]})
    assert "human_ab" in r.failing and r.gates["human_ab"]["n"] == 12
    r2 = G.evaluate(g, [], Stub(), CFG, judges=panel(("writer", "qwen", Stub())), human={k: 1.0 for k in gids(g)[:5]})
    assert r2.gates["human_ab"]["status"] == "insufficient_data" and r2.failing == ["quality"]


def test_approval_up_is_evidence_but_calibrated_veto_wins():
    jp = panel(("writer", "qwen", Stub()))
    r = G.evaluate(golden(), heldout(), Stub(), CFG, judges=jp)
    assert r.decision == "promote" and r.gates["quality"]["source"] == "human:approval"
    jp2 = panel(("gemma", "gemma", Fixed("A")))
    assert G.evaluate(golden(), heldout(), Stub(), CFG, judges=jp2, calib={"gemma": CAL}).decision == "promote"
    worse = golden(champ="Please fix build {i}.", chall="pls fix bad build {i}")
    r3 = G.evaluate(worse, heldout(), Stub(), CFG, judges=panel(("gemma", "gemma", Stub())), calib={"gemma": CAL})
    assert r3.gates["quality"]["source"] == "veto" and r3.decision == "reject"


class Gram(Stub):
    def grammar(self, text):
        return text.count("bad") + text.count("pls")


def test_grammar_gate_and_reffree_path():
    jp = panel(("writer", "qwen", Stub()))
    worse = golden(champ="Please fix build {i}.", chall="pls fix bad build {i}")
    r = G.evaluate(worse, [], Gram(), CFG, judges=jp)
    assert "grammar" in r.failing and r.gates["grammar"]["value"] > 0
    assert G.evaluate(golden(), [], Stub(), CFG, judges=jp).gates["grammar"]["status"] == "unavailable"
    assert G.evaluate(golden(), [], Gram(), CFG, judges=jp).decision == "reject"
    r2 = G.evaluate(golden(), [], Gram(), {**CFG, "allow_reffree_promote": True}, judges=jp)
    assert r2.decision == "promote" and r2.gates["quality"]["provisional"] and r2.metrics["provisional"]
    r3 = G.evaluate(worse, [], Gram(), {**CFG, "grammar_mode": "log"}, judges=jp)
    assert r3.gates["grammar"]["pass"]


def test_grammar_backends(tmp_path):
    assert "X" in GR.masked("run `make test` in ~/cluster/lab now") and "make test" not in GR.masked("run `make test` now")
    cc = GR.CommandCounter([sys.executable, "-c", "import sys; print(sys.stdin.read())"], r"\bteh\b")
    assert cc.count("teh build\nok\nteh end") == 2

    seen = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            seen["body"] = self.rfile.read(int(self.headers["Content-Length"])).decode()
            b = json.dumps({"matches": [{"rule": {"id": "A"}}, {"rule": {"id": "B"}}]}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers(); self.wfile.write(b)

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.handle_request, daemon=True).start()
    lt = GR.LanguageToolHTTP(f"http://127.0.0.1:{srv.server_port}")
    assert lt.count("this are wrong") == 2 and "language=en-US" in seen["body"]
    assert GR.LanguageToolHTTP("http://127.0.0.1:9").count("x") is None
    assert GR.make({}) is None and isinstance(GR.make({"grammar": {"backend": "languagetool"}}), GR.LanguageToolHTTP)


def test_agreement():
    assert EV.agreement([1, 0, 0.5, 1], [1, 1, 1, 0.5]) == (pytest.approx(1.5 / 3), 3)
    assert EV.agreement([1], [0.5]) == (None, 0)


def test_sheet_build_import_and_calibrate(tmp_path):
    pairs = [{"key": f"g{i}", "input": f"pls fix bad build {i}", "x": f"pls fix bad build {i}", "y": f"Please fix build {i}.",
              "stratum": "period", "src_x": "champion", "src_y": "challenger"} for i in range(24)]
    pairs += [{"key": f"t{i}", "input": f"check run {i}", "x": f"Check run {i}.", "y": f"Check run {i + 1} and delete logs.",
               "stratum": "attention", "expect": "x", "src_x": "faithful", "src_y": "drift"} for i in range(6)]
    html = LB.build_sheet(pairs, tmp_path / "s1", "s1")
    page = html.read_text()
    assert html.exists() and page.count('"item"') == 30
    assert "challenger" not in page and "drift" not in page and "expect" not in page
    key = {r["item"]: r["a"] for r in read_jsonl(tmp_path / "s1" / "key.jsonl")}
    assert set(key.values()) == {"x", "y"}
    items = {r["item"]: r for r in read_jsonl(tmp_path / "s1" / "items.jsonl")}
    lab = {}
    for it, a in key.items():
        want = "y" if items[it]["stratum"] == "period" else "x"
        lab[it] = "A" if a == want else "B"
    first = next(iter(lab))
    lab[first] = "same"
    (tmp_path / "exp.json").write_text(json.dumps({"sheet": "s1", "labels": lab}))
    got = LB.import_export(tmp_path / "exp.json", tmp_path / "s1")
    assert got["labels"] == 30 and got["same"] == 1
    assert got["attention_ok"] in ("6/6", "5/5")
    rows = LB.load_all(tmp_path)
    cal = LB.calibrate(rows, panel(("writer", "qwen", Stub())))["writer"]
    assert cal["agree_period"] == 1.0 and cal["n"] == 29 and cal["n_period"] in (23, 24)
    assert cal["agree"] < 1.0
    votes = LB.period_votes(tmp_path, "s1")
    assert set(votes.values()) <= {0.0, 0.5, 1.0} and len(votes) == 24


def test_period_pairs_skip_identical():
    g = golden(n_rw=10, n_keep=2)
    g[0]["chall_out"] = g[0]["champ_out"]
    pp = LB.period_pairs(g, n=30)
    assert len(pp) == 9 and all(p["stratum"] == "period" for p in pp)


def test_replay_reproduces_the_gate(tmp_path):
    gram = type("Gm", (), {"count": staticmethod(lambda t: t.count("bad"))})()
    rec = SC.Recorder(Stub(), panel(("writer", "qwen", Stub()), ("gemma", "gemma", Stub())), gram)
    g = golden()
    r1 = G.evaluate(g, [], rec, CFG, judges=rec.panel, calib={"gemma": CAL})
    log = json.loads(json.dumps({"log": rec.log, "panel": {n: {"family": j["family"]} for n, j in rec.panel.items()}}))
    rp = SC.Replay(log["log"], log["panel"])
    r2 = G.evaluate(g, [], rp, CFG, judges=rp.panel, calib={"gemma": CAL})
    assert r1.decision == r2.decision == "promote" and r1.gates == r2.gates
    assert rp.can_judge(g[0]["input"], g[0]["champ_out"], g[0]["chall_out"]) and not rp.can_judge("x", "y", "z")
