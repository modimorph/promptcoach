import datetime as dt
import importlib.util
import json
import sys
from pathlib import Path

import pytest

PCDIR = Path(__file__).resolve().parent.parent / "pc"
spec = importlib.util.spec_from_file_location("day_lab", PCDIR / "day_lab.py")
D = importlib.util.module_from_spec(spec)
sys.modules["day_lab"] = D
spec.loader.exec_module(D)

TZ = D.G.tz()
NOON = dt.datetime(2026, 11, 24, 14, 0, tzinfo=TZ)


def sched(arms, **entry):
    return {"week": {"start": "2026-11-20", "end": "2026-11-27"},
            "day_rules": {"never": "19:30-06:30", "stop_by": "19:00", "port": 8083, "url": "http://100.100.0.10:8083",
                          "own_mb": 3600, "requests": 3, "bench_reps": 5, "log": r"C:\cluster\logs\coach-lab.log"},
            "day": [{"date": "2026-11-24", "id": "T", "arms": arms, **entry}]}


class Proc:
    def __init__(self):
        self.dead = False

    def poll(self):
        return 1 if self.dead else None

    def terminate(self):
        self.dead = True


class Env:

    def __init__(self, tmp, exists=lambda p: True, now=NOON, guard=(True, "")):
        self.popens, self.runs, self.posts = [], [], []
        self.up = False
        self.exists_fn = exists
        self.now = now
        self.guard = guard
        self.tmp = tmp
        D.WSL_C = str(tmp / "c")

    def lab(self, arms, **entry):
        s = sched(arms, **entry)
        return D.Lab({"period": {}, "guard": {}}, s, dt.date(2026, 11, 24), self.tmp / "out", now_fn=lambda: self.now,
                     guard_fn=lambda: self.guard, run_fn=self.run, popen_fn=self.popen, health_fn=self.health,
                     post_fn=self.post, sleep=lambda s: None, exists_fn=self.exists_fn, prompts=["p1", "p2", "p3"])

    def popen(self, cmd, **kw):
        self.popens.append(cmd)
        self.up = True
        return Proc()

    def health(self):
        return self.up

    def run(self, cmd, **kw):
        self.runs.append(cmd)
        if cmd[-1] == "-Port" or "coach-stop.ps1" in " ".join(cmd):
            self.up = False
        if "llama-quantize.exe" in cmd[0]:
            Path(D.wsl_path(cmd[-2])).parent.mkdir(parents=True, exist_ok=True)
            Path(D.wsl_path(cmd[-2])).write_text("x")
        return type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})()

    def post(self, url, body, stream, timeout):
        self.posts.append(body)
        return {"ttft_ms": 50, "total_ms": 200 + len(self.posts), "timings": {
            "prompt_n": 80, "predicted_n": 20, "predicted_ms": 100.0, "predicted_per_token_ms": 5.0,
            "draft_n": 10, "draft_n_accepted": 5}}


@pytest.fixture
def env(tmp_path):
    old = D.WSL_C
    yield Env(tmp_path)
    D.WSL_C = old


def stops(e):
    return [r for r in e.runs if "coach-stop.ps1" in " ".join(r)]


def test_clock_window():
    r = sched([])["day_rules"]
    assert D.clock_ok(r, dt.datetime(2026, 11, 24, 3, 0, tzinfo=TZ))[0] is False
    assert D.clock_ok(r, dt.datetime(2026, 11, 24, 6, 29, tzinfo=TZ))[0] is False
    assert D.clock_ok(r, dt.datetime(2026, 11, 24, 14, 0, tzinfo=TZ))[0] is True
    ok, why = D.clock_ok(r, dt.datetime(2026, 11, 24, 19, 10, tzinfo=TZ))
    assert not ok and "stop_by" in why
    assert not D.clock_ok(r, dt.datetime(2026, 11, 24, 20, 30, tzinfo=TZ))[0]
    assert D.allowed_window("19:30-06:30") == "06:30-19:30"


def test_run_day_refuses_inside_never_window(env):
    env.now = dt.datetime(2026, 11, 24, 21, 0, tzinfo=TZ)
    lab = env.lab(["base", "plain"])
    assert lab.run_day() == 0
    assert env.popens == [] and stops(env) == []
    assert {a["status"] for a in lab.summary["arms"].values()} == {"skip"}


def test_time_rechecked_between_arms(env):
    lab = env.lab(["base", "plain"])
    times = iter([NOON, dt.datetime(2026, 11, 24, 19, 5, tzinfo=TZ), dt.datetime(2026, 11, 24, 19, 5, tzinfo=TZ)])
    lab.now = lambda: next(times)
    lab.run_day()
    a = lab.summary["arms"]
    assert a["base"]["status"] == "ok" and a["plain"]["status"] == "skip" and "stop_by" in a["plain"]["reason"]
    assert len(env.popens) == 1


def test_main_no_entry_exit0(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(D.W, "load", lambda: sched(["base"]))
    assert D.main(["--date", "2026-11-26", "--dry-run"]) == 0
    assert "no [[day]] entry" in capsys.readouterr().out


def test_guard_refusal_exit3(env):
    env.guard = (False, "reserved by comfy")
    lab = env.lab(["base", "nofa"])
    assert lab.run_day() == 3
    assert env.popens == []
    assert all(a["status"] == "skip" and "reserved by comfy" in a["reason"] for a in lab.summary["arms"].values())
    assert json.loads((env.tmp / "out" / "summary.json").read_text())["arms"]["base"]["status"] == "skip"


def test_guard_cfg_uses_day_window_and_own_mb(env, monkeypatch):
    seen = {}
    monkeypatch.setattr(D.G, "check", lambda cfg, now=None, **k: seen.update(cfg=cfg) or (True, ""))
    lab = D.Lab({"period": {"train_window": "20:00-06:00"}, "guard": {"own_mb": 0}}, sched(["base"]), dt.date(2026, 11, 24),
                env.tmp / "o", now_fn=lambda: NOON)
    assert lab.guard() == (True, "")
    assert seen["cfg"]["period"]["train_window"] == "06:30-19:30" and seen["cfg"]["guard"]["own_mb"] == 3600
    assert lab.cfg["period"]["train_window"] == "20:00-06:00"


LORA_A = D.LORA_DIR + r"\qwen35-a.gguf"


@pytest.mark.parametrize("arm,model,flags,envs,extra", [
    ("base", D.M_Q4, "", "", {}),
    ("plain", D.M_Q4, "", "", {"mode": "plain"}),
    ("nocache", D.M_Q4, "", "", {"no_cache": True}),
    ("nographs", D.M_Q4, "", "GGML_CUDA_DISABLE_GRAPHS=1", {}),
    ("nofa", D.M_Q4, "-fa off", "", {}),
    ("ngram-simple", D.M_Q4, "--spec-type ngram-simple", "", {}),
    ("ngram-mod", D.M_Q4, "--spec-type ngram-mod", "", {}),
    ("mtp", D.M_Q4, "--spec-type draft-mtp", "", {}),
    ("draft", D.M_Q4, f'-md "{D.M_DRAFT}"', "", {}),
    ("lora-1", D.M_Q4, f"--lora {LORA_A}", "", {}),
    ("q8", D.M_Q8, "", "", {}),
    ("nofusion", D.M_Q4, "", "GGML_CUDA_DISABLE_FUSION=1", {}),
    ("ngram-simple-nographs", D.M_Q4, "--spec-type ngram-simple", "GGML_CUDA_DISABLE_GRAPHS=1", {}),
    ("quant:Q6_K", D.GGUF4B + r"\Qwen3.5-4B-Q6_K.gguf", "", "", {}),
    ("quant:IQ4_XS", D.GGUF4B + r"\Qwen3.5-4B-IQ4_XS.gguf", "", "", {}),
    ("quant:Q4_K_M", D.M_Q4, "", "", {}),
    ("quant:Q4_K_M+out-q4_K", D.GGUF4B + r"\Qwen3.5-4B-Q4_K_M-outq4K.gguf", "", "", {}),
])
def test_arm_plan_and_file(env, arm, model, flags, envs, extra):
    p = env.lab([arm]).resolve(arm)
    assert (p["model"], p["flags"], p["env"], p["extra"]) == (model, flags, envs, extra)
    txt = D.Lab.arm_file_text(p)
    lines = txt.split("\r\n")
    assert lines[0] == model and lines[1] == flags
    assert (("ENV " + envs) in lines) == bool(envs)
    assert p["bench"] == arm.startswith("quant:")


def test_lora_swap_scales_and_both_adapters(env):
    lab = env.lab(["lora-swap-a"])
    a, b = lab.resolve("lora-swap-a"), lab.resolve("lora-swap-b")
    assert a["key"] == b["key"]
    assert "--lora-init-without-apply" in a["flags"] and "qwen35-b.gguf" in a["flags"]
    assert json.loads(a["extra"]["lora"])[0]["scale"] == 1.0 and json.loads(b["extra"]["lora"])[1]["scale"] == 1.0


def test_merged_picks_newest_challenger(env, tmp_path):
    base = tmp_path / "c" / "models" / "prompt-coach" / "challenger"
    for i, per in enumerate(["p00001-202611192000", "p00002-202611202000"]):
        f = base / per / "merged-Q4_K_M.gguf"
        f.parent.mkdir(parents=True)
        f.write_text("x")
        import os
        os.utime(f, (1000 + i, 1000 + i))
    env.exists_fn = lambda p: True
    lab = env.lab(["merged"])
    lab.exists = lambda w: True
    assert lab.resolve("merged")["model"].endswith(r"challenger\p00002-202611202000\merged-Q4_K_M.gguf")


def test_combo_flags_and_model(env):
    lab = env.lab(["combo"], combo_flags="--spec-type ngram-simple", combo_model="Q4_K_M+out-q4_K")
    p = lab.resolve("combo")
    assert p["flags"] == "--spec-type ngram-simple" and p["model"].endswith("Q4_K_M-outq4K.gguf") and not p["bench"]
    lab2 = env.lab(["combo"], combo_flags="--spec-type ngram-simple", combo_model="Q4_K_M")
    assert lab2.resolve("combo")["model"] == D.M_Q4


def test_skip_missing_inputs(env):
    have = {D.M_Q4}
    env.exists_fn = lambda p: p in have
    lab = env.lab(["quant:Q6_K", "q8", "draft", "lora-1", "merged", "mtp", "nofa", "bogus"])
    lab.exists = env.exists_fn
    lab.make_loras = lambda: (_ for _ in ()).throw(D.Skip("dummy LoRA GGUFs missing"))
    reasons = {}
    for n in ["quant:Q6_K", "q8", "draft", "lora-1", "merged", "bogus"]:
        with pytest.raises(D.Skip) as ei:
            lab.resolve(n)
        reasons[n] = str(ei.value)
    assert "F16" in reasons["quant:Q6_K"] and "Q8_0" in reasons["q8"] and "draft" in reasons["draft"]
    assert "merged" in reasons["merged"] and "unknown arm" in reasons["bogus"]
    assert lab.resolve("mtp")["model"] == D.M_Q4


def test_mtp_skipped_on_fallback_model(env, tmp_path):
    (tmp_path / "c" / "cluster").mkdir(parents=True)
    (tmp_path / "c" / "cluster" / "big-model.txt").write_text("C:\\models\\gguf\\Qwen3-1.7B-Q4_K_M.gguf\n")
    env.exists_fn = lambda p: "Qwen3.5" not in p
    lab = env.lab(["mtp"])
    with pytest.raises(D.Skip, match="MTP"):
        lab.resolve("mtp")


def test_skipped_arm_does_not_stop_the_day(env):
    env.exists_fn = lambda p: p != D.M_F16 and "Q6_K" not in p
    lab = env.lab(["quant:Q6_K", "base"])
    assert lab.run_day() == 0
    a = lab.summary["arms"]
    assert a["quant:Q6_K"]["status"] == "skip" and a["base"]["status"] == "ok"


def test_flag_missing_in_build_skips(env):
    lab = env.lab(["mtp"])
    lab.dry = False
    lab.run = lambda cmd, **k: type("R", (), {"returncode": 0, "stdout": "usage: --spec-type --lora", "stderr": ""})()
    assert lab.resolve("ngram-simple")["flags"]
    lab.help_text = "usage: -fa --lora"
    with pytest.raises(D.Skip, match="--spec-type"):
        lab.resolve("ngram-mod")


def test_quantize_called_with_output_tensor_type(env):
    f16_only = lambda p: p == D.M_F16 or p == D.M_Q4 or p.endswith("llama-quantize.exe")
    env.exists_fn = f16_only
    lab = env.lab(["quant:Q4_K_M+out-q4_K"])
    lab.exists = lambda p: f16_only(p) or Path(D.wsl_path(p)).exists()
    p = lab.resolve("quant:Q4_K_M+out-q4_K")
    q = [r for r in env.runs if r[0].endswith("llama-quantize.exe")][0]
    assert q[1:3] == ["--output-tensor-type", "q4_K"] and q[3] == D.M_F16 and q[-1] == "Q4_K_M"
    assert q[4].endswith(".tmp") and Path(D.wsl_path(p["model"])).exists()


def test_full_run_commands_and_rows(env):
    lab = env.lab(["base", "quant:Q6_K"])
    log = Path(D.wsl_path(r"C:\cluster\logs\coach-lab.log"))
    log.parent.mkdir(parents=True)
    log.write_text("load: fused Gated Delta Net (autoregressive) enabled\n")
    assert lab.run_day() == 0
    assert len(env.popens) == 2
    c = env.popens[0]
    assert c[-4:] == ["-Port", "8083", "-Log", r"C:\cluster\logs\coach-lab.log"] and c[0] == "powershell.exe"
    assert any(x.endswith("coach-serve.ps1") for x in c)
    assert all(s[-2:] == ["-Port", "8083"] for s in stops(env)) and len(stops(env)) == 2
    assert not any("8085" in " ".join(r) for r in env.runs)
    assert len(env.posts) == 2 * (1 + 3)
    rows = [json.loads(x) for x in (env.tmp / "out" / "latency.jsonl").read_text().splitlines()]
    assert len(rows) == 6 and rows[0]["ms_per_tok"] == 5.0
    s = json.loads((env.tmp / "out" / "summary.json").read_text())
    assert s["arms"]["base"]["n"] == 3 and s["arms"]["base"]["acceptance"] == 0.5
    assert "fused Gated Delta Net" in s["k2_fused_gdn"]
    assert any(r[0].endswith("llama-bench.exe") and "-fa" in r and "jsonl" in r for r in env.runs)
    assert sum(r[0].endswith("llama-bench.exe") for r in env.runs) == 1
    arm_file = Path(D.wsl_path(D.PC_SERVE + r"\arm-day-base.txt")).read_text()
    assert arm_file.startswith(D.M_Q4)


def test_swap_arms_share_one_server(env):
    lab = env.lab(["lora-swap-a", "lora-swap-b"])
    lab.run_day()
    assert len(env.popens) == 1 and len(stops(env)) == 1
    assert [b.get("lora") for b in env.posts[-3:]][0][1]["scale"] == 1.0
    assert lab.summary["arms"]["lora-swap-b"]["status"] == "ok"


def test_server_start_failure_recorded_and_next_arm_runs(env):
    n = {"i": 0}
    orig = env.popen

    def popen(cmd, **kw):
        n["i"] += 1
        p = orig(cmd, **kw)
        if n["i"] == 1:
            p.dead = True
            env.up = False
        return p
    env.popen = popen
    lab = env.lab(["nofa", "base"])
    lab.popen = popen
    lab.run_day()
    a = lab.summary["arms"]
    assert a["nofa"]["status"] == "fail" and "exited early" in a["nofa"]["reason"] and a["base"]["status"] == "ok"


def test_foreign_server_on_port_is_never_stopped(env):
    env.up = True
    lab = env.lab(["base", "plain"])
    lab.run_day()
    assert env.popens == [] and stops(env) == []
    assert lab.summary["arms"]["base"]["status"] == "fail" and lab.summary["arms"]["plain"]["status"] == "skip"


def test_request_error_is_a_fail_not_a_crash(env):
    lab = env.lab(["base"])
    lab.post = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("HTTP 500"))
    assert lab.run_day() == 0
    assert lab.summary["arms"]["base"]["status"] == "fail" and len(stops(env)) == 1


def test_summary_math():
    rows = [{"total_ms": t, "ttft_ms": t / 10, "ms_per_tok": t / 20, "draft_n": 10, "draft_accepted": 4}
            for t in (100, 200, 300, 400, 500, 600, 700, 800, 900, 1000)]
    s = D.summarize(rows)
    assert s["n"] == 10 and s["median_total_ms"] == 550 and s["p90_total_ms"] == 900
    assert s["median_ttft_ms"] == 55 and s["median_ms_per_tok"] == 27.5 and s["acceptance"] == 0.4
    e = D.summarize([{"total_ms": 100, "ttft_ms": None, "ms_per_tok": None}])
    assert e["acceptance"] is None and e["median_ms_per_tok"] is None and e["p90_total_ms"] == 100
    assert D.summarize([])["median_total_ms"] is None
