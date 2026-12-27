import json

from coachlab import config as C
from coachlab import prompts as PR
from coachlab import recal as RC
from coachlab import teacher as TE
from coachlab import datasets as D


def ev(i, dec, pv=None, versions=None, appr=None, orig="helo wrld", rw="Hello world."):
    e = {"id": f"id{i:06d}", "ts": "2026-11-21T10:00:00+03:00", "original": orig, "rewrite": rw, "decision": dec}
    if pv:
        e["prompt_version"] = pv
    if versions:
        e["versions"] = [{"text": t, "prompt_version": p} for t, p in versions]
        e["approved_version"] = appr
    return e


def test_one_shared_file_everywhere():
    base = PR.rewrite_system()
    assert PR.base_version() == "v0" and base == (PR.DIR / "rewrite_v0.txt").read_text().strip()
    assert D.rewrite_system() == base and D.rewrite_system("rewrite_v0") == base and D.rewrite_system("v6") == PR.rewrite_system("v6")
    assert TE.system_prompt().startswith(base)
    assert "B2/C1" in PR.rewrite_system("v6") and "B2/C1" not in base


def test_stats_and_click_pairs():
    evs = [ev(1, "approve", "v0"), ev(2, "deny", "v0"), ev(3, "approve", "v6", [("a", "v0"), ("b", "v6")], 2),
           ev(4, "approve", "v0", [("a", "v0"), ("b", "v6")], 1), ev(5, "deny", "v6", [("a", "v0"), ("b", "v6")]), ev(6, "approve")]
    s = PR.stats(evs)
    assert s["both"] == 3 and s["both_approved"] == 2 and s["v6_pref"] == 1 and s["v6_pref_rate"] == 0.5
    assert s["per_pv"]["v0"] == {"shown": 5, "approved": 2, "rate": 0.4}
    assert s["per_pv"]["v6"]["shown"] == 3 and s["per_pv"]["v6"]["approved"] == 1
    assert s["per_pv"]["legacy"]["approved"] == 1
    pairs = PR.click_pairs(evs)
    assert [(p["chosen_pv"], p["rejected_pv"]) for p in pairs] == [("v6", "v0"), ("v0", "v6")]
    assert "approve rate by prompt" in PR.line(evs) and "text" not in PR.line(evs)


def test_datasets_keep_versions_apart(cfg, tmp_path):
    d = C.P(cfg["paths"]["data_dir"])
    (d / "clean").mkdir(parents=True)
    rows = [ev(i, "approve", "v0", orig=f"fix thing number {i} pls", rw=f"Please fix thing number {i}.") for i in range(3)]
    rows += [ev(10 + i, "approve", "v6", orig=f"other task number {i}", rw=f"Other task number {i}.") for i in range(2)]
    rows += [ev(20, "approve", orig="old default text here", rw="Old default text here.")]
    for r in rows:
        r.update({"source": "typed", "app": "a", "final_text": r["rewrite"], "latency_ms": 1, "model_version": "m"})
    (d / "clean" / "events.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (d / "clean" / "prompts.jsonl").write_text("")
    n = D.build(cfg, "p1")
    assert n["events_by_prompt"] == {"v0": 3, "v6": 2, "legacy": 1}
    out = d / "datasets" / "p1"
    assert (out / "events_by_prompt" / "v6.jsonl").exists() and (out / "events_by_prompt" / "legacy.jsonl").exists()
    assert n["events_train"] + n["events_heldout"] <= 3


def test_recal_waits_then_writes(cfg, tmp_path):
    d = C.P(cfg["paths"]["data_dir"])
    (d / "clean").mkdir(parents=True)
    evs = [ev(i, "approve", "v0", orig=f"o{i}", rw=f"r{i}") for i in range(20)] + [ev(100 + i, "deny", "v0", orig=f"o{i}x", rw=f"r{i}x") for i in range(5)]
    (d / "clean" / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in evs))
    r = RC.run(cfg, embed=lambda pairs: [0.9] * len(pairs))
    assert r["ready"] is False and r["n_labelled"] == 25
    assert not (C.P(cfg["paths"]["state_dir"]) / "emb_floor.json").exists()
    assert C.load(C.LAB / "config.toml")["gate"]["emb_min"] == 0.80
    evs += [ev(200 + i, "approve", "v0", orig=f"p{i}", rw=f"q{i}") for i in range(5)]
    (d / "clean" / "events.jsonl").write_text("".join(json.dumps(e) + "\n" for e in evs))
    cos = {}
    def embed(pairs):
        return [0.95 - 0.01 * (i % 10) if not a.endswith("x") else 0.40 for i, (a, b) in enumerate(pairs)]
    r = RC.run(cfg, embed=embed)
    assert r["ready"] and r["n_labelled"] == 30 and 0.5 <= r["emb_min"] <= 0.9 and r["deny_below_floor"] == 5
    f = C.P(cfg["paths"]["state_dir"]) / "emb_floor.json"
    assert json.loads(f.read_text())["emb_min"] == r["emb_min"]
    c2 = {"paths": cfg["paths"], "gate": {"emb_min": 0.80}}
    C.apply_emb_floor(c2)
    assert c2["gate"]["emb_min"] == r["emb_min"]


def test_compute_floor_clamps():
    assert RC.compute_floor([0.2] * 20, [])["emb_min"] == 0.5
    assert RC.compute_floor([0.99] * 20, [])["emb_min"] == 0.9
