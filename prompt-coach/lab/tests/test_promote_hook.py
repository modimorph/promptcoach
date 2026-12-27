import json
import sys
import types
from pathlib import Path

import pytest

from coachlab import promote_hook as PH
from coachlab import pc_stages as PS
from coachlab.ledger import Ledger

CID = "lora-p00001-202611200000-sft-abc123"


class Fake:
    def __init__(self, serve_ok=True):
        self.calls, self.serve_ok = [], serve_ok
        self.arm_at_restart = []

    def sh(self, cmd, timeout=240):
        self.calls.append(cmd)
        self.arm_at_restart.append(self.arm.read_text() if self.arm.exists() else None)
        return 0, ""

    def http(self, url, body=None, timeout=60):
        if url.endswith("/health"):
            return (200, {}) if self.serve_ok else (_ for _ in ()).throw(OSError("refused"))
        return 200, {"choices": [{"message": {"content": "Please fix the bug in the login page."}}]}


@pytest.fixture
def env(tmp_path):
    serve, models = tmp_path / "serve", tmp_path / "models"
    serve.mkdir()
    d = models / "challenger" / "p00001-202611200000"
    d.mkdir(parents=True)
    (d / "lora-f16.gguf").write_bytes(b"x")
    (serve / "arm-default.txt").write_text("OLD\n")
    f = Fake()
    h = PH.Hook(serve, models, sh=f.sh, http=f.http, sleep=lambda s: None, log=lambda s: None, hosts=("h",))
    f.arm = h.arm
    return h, f, d


def test_lora_mode_writes_arm_and_restarts(env):
    h, f, d = env
    assert h.run(CID) == 0
    t = h.arm.read_text().split("\n")
    assert t[0] == PH.BASE_Q4 and t[1].startswith("--lora ") and t[1].endswith(r"p00001-202611200000\lora-f16.gguf")
    assert "PORT 8085" in t
    assert len(f.calls) == 1 and f.calls[0][-2:] == ["-Port", "8085"]
    assert f.arm_at_restart[0] is not None and "--lora" in f.arm_at_restart[0]


def test_merged_mode_from_parity(env):
    h, f, d = env
    (d / "merged-f16.gguf").write_bytes(b"x")
    (d / "merged-Q4_K_M.gguf").write_bytes(b"x")
    (d / "parity.json").write_text(json.dumps({"mode": "merged"}))
    assert h.run(CID) == 0
    t = h.arm.read_text().split("\n")
    assert t[0].endswith("merged-Q4_K_M.gguf") and t[1] == "PORT 8085"


def test_sglang_mode_fails_without_touching_serving(env):
    h, f, d = env
    (d / "parity.json").write_text(json.dumps({"mode": "sglang"}))
    assert h.run(CID) == 4
    assert f.calls == [] and h.arm.read_text() == "OLD\n"


def test_health_failure_restores_old_arm_and_restarts_again(env):
    h, f, d = env
    f.serve_ok = False
    h.check = lambda wait_s=150, _c=h.check: _c(wait_s=0)
    assert h.run(CID) == 7
    assert h.arm.read_text() == "OLD\n"
    assert len(f.calls) == 2
    assert f.arm_at_restart[1] == "OLD\n"


def test_missing_gguf_and_no_converter_fails(env):
    h, f, d = env
    (d / "lora-f16.gguf").unlink()
    assert h.run(CID) == 3 and f.calls == []


def test_converter_runs_when_gguf_missing(env):
    h, f, d = env
    (d / "lora-f16.gguf").unlink()
    h.convert_cmd = ["conv"]
    orig = f.sh

    def sh(cmd, timeout=240):
        if cmd[0] == "conv":
            (d / "lora-f16.gguf").write_bytes(b"x")
            return 0, ""
        return orig(cmd, timeout)
    h.sh = sh
    assert h.run(CID) == 0


def test_dry_promote_of_base_is_a_noop_swap(env):
    h, f, d = env
    assert h.run("base") == 0
    assert h.arm.read_text().split("\n")[:2] == [PH.BASE_Q4, "PORT 8085"]


def test_bad_id(env):
    h, f, d = env
    assert h.run("weird") == 2


def test_failed_hook_goes_through_the_existing_rollback(tmp_path):
    state = tmp_path / "state"
    rd = state / "runs" / "p1"
    rd.mkdir(parents=True)
    (rd / "gate.json").write_text(json.dumps({"decision": "promote", "failing": [], "gates": {}}))
    script = tmp_path / "hook.py"
    script.write_text("import sys; sys.exit(7)\n")
    hook = f"{sys.executable} {script} --adapter {{adapter}} --id {{id}} --base {{base}}"
    cfg = {"train": {"base_model": "base"}, "serve": {"promote_hook": hook}}
    st = {"done": {"train": {"id": "lora-p1-sft-abc123", "adapter": "/a/p1"}, "choose_arm": {"arm": "sft", "addresses": []}}}
    ctx = types.SimpleNamespace(cfg=cfg, period="p1", run_dir=rd, ledger=Ledger(state), state=st, log=lambda s: None)
    out = PS.decide(ctx)
    assert out["hook_rc"] == 7
    assert ctx.ledger.champion()["id"] == "base"
    assert any(e.get("type") == "rollback" for e in ctx.ledger.entries())


def test_bluegreen_mode_calls_script_not_restart(env):
    h, f, d = env
    (h.serve_dir / "arms.json").write_text("{}")
    assert h.run(CID) == 0
    assert len(f.calls) == 1 and f.calls[0][5].endswith("coach-bluegreen.ps1") and "-Model" in f.calls[0]
    assert not any("coach-restart" in c for c in f.calls[0])


def test_bluegreen_failure_keeps_old_and_does_not_restart(env):
    h, f, d = env
    (h.serve_dir / "arms.json").write_text("{}")
    h.sh = lambda cmd, timeout=240: (f.calls.append(cmd) or (4, "spare not healthy"))
    assert h.run(CID) == 6 and len(f.calls) == 1 and h.arm.read_text() == "OLD\n"
