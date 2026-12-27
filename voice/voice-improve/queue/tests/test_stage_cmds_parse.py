import subprocess, sys
from pathlib import Path
import pytest
import run as R

ROOT = Path(__file__).resolve().parents[2]
CFG = R.load_config(str(ROOT / "config.toml"))
STAGES = [s for s in CFG["stage"] if s.get("cmd") and any(a.endswith(".py") for a in s["cmd"][:3])]

STUB = ("import sys, runpy, argparse\n"
        "script, args = sys.argv[1], sys.argv[2:]\n"
        "orig = argparse.ArgumentParser.parse_args\n"
        "def pa(self, *a, **k):\n"
        "    r = orig(self, *a, **k); print('PARSED_OK'); sys.exit(0)\n"
        "argparse.ArgumentParser.parse_args = pa\n"
        "import os; sys.path.insert(0, os.path.dirname(script)); sys.argv = [script] + args\n"
        "runpy.run_path(script, run_name='__main__')\n")

@pytest.mark.parametrize("st", STAGES, ids=lambda s: s["name"])
def test_stage_cmd_parses(st):
    cmd = R.expand(st["cmd"], CFG, sys.executable)
    script = cmd[1].replace(CFG["paths"]["root"], str(ROOT))
    if not Path(script).exists():
        pytest.skip("script missing (stage logs pending)")
    r = subprocess.run([sys.executable, "-c", STUB, script] + cmd[2:], capture_output=True, text=True, timeout=60)
    assert "PARSED_OK" in r.stdout, f"{cmd}\n{r.stderr[-600:]}"


MCFG = R.load_config(str(ROOT / "config.merged.toml"))
MSTAGES = [s for s in MCFG["stage"] if s.get("cmd") and any(a.endswith(".py") for a in s["cmd"][:3])]


@pytest.mark.parametrize("st", MSTAGES, ids=lambda s: "merged-" + s["name"])
def test_merged_stage_cmd_parses(st):
    cmd = R.expand(st["cmd"], MCFG, sys.executable, "19:00")
    script = cmd[1].replace(MCFG["paths"]["root"], str(ROOT))
    if not Path(script).exists():
        pytest.skip("script missing (stage logs pending)")
    r = subprocess.run([sys.executable, "-c", STUB, script] + cmd[2:], capture_output=True, text=True, timeout=60)
    assert "PARSED_OK" in r.stdout, f"{cmd}\n{r.stderr[-600:]}"


def test_rw_cycle_stage_wired():
    names = [s["name"] for s in CFG["stage"]]
    assert "rw_cycle" in names and names.index("rw_cycle") < names.index("coach_rewriter")
    st = CFG["stage"][names.index("rw_cycle")]
    assert st["cmd"][-2:] in (["--deadline", CFG["slot"]["gpu_deadline"]], ["--deadline", "{slot_end}"])
    assert "COACH_OVERLAY=" + "/mnt/c/cluster/prompt-coach/lab/config.pc.toml" in st["env"][0]
