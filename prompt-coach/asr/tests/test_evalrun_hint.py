from pathlib import Path

from asrlab import evalrun as E, hint as H, store
from conftest import wjsonl


def test_arms_and_cache(root):
    v = {"terms": [{"term": f"T{i}x"} for i in range(120)]}
    a = E.arms(v)
    assert set(a) == {"base", "lang_auto"} | {f"bias_k{k}_{o}" for k in (20, 50, 100) for o in ("rank", "alpha")}
    assert a["bias_k20_rank"]["context"].count(",") == 19
    items = [{"key": f"k{i}", "audio": Path(f"/x/{i}.wav"), "ref": "hello world"} for i in range(3)]
    calls = []

    def fake(audio, model=None, **params):
        calls.append((audio, params)); return {"text": "hello word" if params.get("context") else "hello world", "secs": 0.1}
    h1 = E.run_arm(root, "synth", items, "bias_k20_rank", a["bias_k20_rank"], "m", transcribe=fake, idle=None)
    h2 = E.run_arm(root, "synth", items, "bias_k20_rank", a["bias_k20_rank"], "m", transcribe=fake, idle=None)
    assert h1 == h2 and len(calls) == 3
    base = E.run_arm(root, "synth", items, "base", {}, "m", transcribe=fake, idle=None)
    s = E.score(items, h1, base, ["world"])
    assert s["wer"] == 0.5 and s["vs_base"]["delta"] == -0.5 and s["recall"] == 0.0
    g = E.bias_gate(s, E.score(items, base, None, ["world"]), None, None, min_n=3)
    assert not g["pass"] and "wer_gain_lb_gt_0" in g["failing"] and "general_wer_rise_le_0.3" in g["failing"]


def test_load_gold_set(root):
    keys = [f"g{i}" for i in range(30)]
    rows = []
    for k in keys:
        p = root / f"data/audio/2026-11-21/{k}.opus"; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b"x")
        rows.append({"key": k, "audio_ref": f"audio/2026-11-21/{k}.opus", "stt_raw": "a", "gold": "a", "status": "verified"})
    wjsonl(store.gold_path(root), rows)
    s = E.load_set(root, "gold")
    assert {x["key"] for x in s} == {k for k in keys if store.is_heldout(k)}
    assert len(E.load_set(root, "gold_all")) == 30


def test_hint_eval():
    v = {"terms": [{"term": "Hammerspoon"}], "mishear": [{"heard": "hammer spoon", "meant": "Hammerspoon", "n": 2}]}
    t = H.hint_text(v)
    assert "DICTATED" in t and "Hammerspoon" in t and "'hammer spoon' -> 'Hammerspoon'" in t
    items = [{"text": "open hammer spoon /etc/x", "spans": [{"meant": "Hammerspoon"}]}] * 30
    res = H.evaluate(items, lambda t: t, lambda t: "open Hammerspoon /etc/x", lambda o, r: [] if "/etc/x" in r else ["/etc/x"])
    assert res["fix_rate_base"] == 0 and res["fix_rate_hint"] == 1 and res["pass"]
