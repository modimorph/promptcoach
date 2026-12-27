import plistlib
import subprocess
from pathlib import Path

S = Path(__file__).resolve().parent.parent / "scheduler"


def test_shell_scripts_parse_with_system_bash():
    for f in S.glob("*.sh"):
        r = subprocess.run(["/bin/bash", "-n", str(f)], capture_output=True, text=True)
        assert r.returncode == 0, (f.name, r.stderr)


def test_launchd_plists():
    for name, hour in (("com.cluster.coach.harvest.plist", 18), ("com.cluster.coach.report.plist", 8)):
        d = plistlib.loads((S / name).read_bytes())
        assert d["StartCalendarInterval"]["Hour"] == hour and (S / Path(d["ProgramArguments"][1]).name).exists()


def test_pc_task_points_at_nightly_script():
    ps = (S / "install_pc_task.ps1").read_text()
    assert "pc_nightly.sh" in ps and "S4U" in ps and "IgnoreNew" in ps
    assert "--max-attempts" in (S / "pc_nightly.sh").read_text()


def test_pc_nightly_has_base_model_and_offline_hub():
    import tomllib
    pc = tomllib.loads((S.parent / "config.pc.toml").read_text())
    assert pc["train"]["base_model"], "empty base_model: choose_arm stops the period"
    sh = (S / "pc_nightly.sh").read_text()
    assert "HF_HUB_OFFLINE=1" in sh and "TRANSFORMERS_OFFLINE=1" in sh


def test_push_tar_has_no_appledouble():
    assert "COPYFILE_DISABLE=1" in (S / "push_to_pc.sh").read_text()


def test_pc_off_midnight_window_20_nov_2026():
    import datetime as dt, json, re, tomllib
    from coachlab import guard as G
    cfg = tomllib.loads((S.parent / "config.toml").read_text())
    assert cfg["period"]["train_window"] == "19:00-21:30"
    day = dt.datetime(2026, 11, 20, 20, 0)
    ws, we = G.window_bounds(cfg["period"]["train_window"], day)
    assert (ws.hour, ws.minute, we.hour, we.minute, we.day) == (19, 0, 21, 30, 20)
    assert not G.in_train_window(cfg["period"]["train_window"], dt.datetime(2026, 11, 21, 0, 30))
    assert G.in_train_window(cfg["period"]["train_window"], dt.datetime(2026, 11, 20, 21, 29))
    assert not G.in_train_window(cfg["period"]["train_window"], dt.datetime(2026, 11, 20, 21, 30))
    for f in ("install_pc_tasks.ps1", "../../ops/pc/apply-24x7.ps1"):
        ps = (S / f).read_text()
        assert "-Hours 2 -Minutes 35" in ps and "-RepetitionDuration (New-TimeSpan -Hours 2)" in ps and "Hours 10" not in ps, f
    sh = (S / "pc_nightly.sh").read_text()
    assert '-ge 1290' in sh and '-lt 1135' in sh
    res = json.loads((Path.home() / "cluster/reservations/prompt-coach.json").read_text()) if (Path.home() / "cluster/reservations/prompt-coach.json").exists() else {"windows": "19:00-23:50"}
    assert (res.get("windows_orig") or res["windows"]) == "19:00-23:50"
