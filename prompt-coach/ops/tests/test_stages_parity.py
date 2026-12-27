import datetime as dt, sys
from pathlib import Path
OPS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(OPS / "pc")); sys.path.insert(0, str(OPS)); sys.path.insert(0, str(OPS.parent / "lab"))
import stages as S, parity as PA
from coachlab import guard as G
from coachlab import config as C

TZ = G.tz()

def test_window_always_open_23h():
    for h, m in [(0, 0), (0, 1), (0, 2), (12, 30), (22, 50), (23, 14), (23, 59), (20, 0)]:
        now = dt.datetime(2026, 11, 19, h, m, 30, tzinfo=TZ)
        w = S.window_now(now)
        s, e = G.window_bounds(w, now)
        assert s <= now < e, (h, m, w, s, e)
        assert (e - now) > dt.timedelta(hours=23, minutes=50), (h, m, w, e - now)
        assert G.in_train_window(w, now)

def test_overrides():
    cfg = C.load()
    cfg = S.apply_overrides(cfg, dt.datetime(2026, 11, 19, 21, 0, tzinfo=TZ), "~/coach/base/x",
                            env={"COACH_WRITER_URL": "http://172.20.0.3:8082/v1", "COACH_PC_HOST": "172.20.0.3"})
    assert cfg["teacher"]["base_url"] == "http://172.20.0.3:8082/v1"
    assert cfg["guard"]["comfy_urls"][0] == "http://172.20.0.3:8188"
    assert cfg["train"]["base_model"].endswith("/coach/base/x") and not cfg["train"]["base_model"].startswith("~")

def test_classify():
    assert S.classify({"done": {"a": {}, "b": {}}}, ["a", "b"]) == 0
    assert S.classify({"done": {"a": {}, "choose_arm": {"stop_period": True}}}, ["choose_arm", "train"]) == 6
    assert S.classify({"done": {"a": {}}, "stopped": "guard"}, ["a", "b"]) == 4

def test_parity_decisions():
    base = ["x"] * 20; same = ["y"] * 20
    r = PA.decide({"base": base, "lora": same, "merged": same}, 0, 0); assert r["mode"] == "lora", r
    r = PA.decide({"base": base, "lora": base, "merged": same}, 0, 0); assert r["mode"] == "merged", r
    r = PA.decide({"base": base, "lora": ["z" * 10] * 20, "merged": ["q" * 10] * 20}, 0, 0); assert r["mode"] == "merged", r
    r = PA.decide({"base": base, "lora": None, "merged": same}, 1, 0); assert r["mode"] == "merged", r
    r = PA.decide({"base": None, "lora": None, "merged": None}, 1, 1); assert r["mode"] == "sglang", r
    near = ["abcdefghij"] * 19 + ["abcdefghiX"]
    r = PA.decide({"base": base, "lora": ["abcdefghij"] * 20, "merged": near}, 0, 0); assert r["mode"] == "lora", r
    assert PA.prefix_agree("abcd", "abXd") == 0.5

def test_parity_pick_uses_dev_split():
    rows = PA.pick(20)
    assert len(rows) == 20 and all(PA.is_dev(r["pid"]) for r in rows)
    from coachlab.datasets import is_dev
    assert all(is_dev(r["pid"], 0.1) for r in rows)

if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1; print("ok", k)
    print(f"{n} passed")
