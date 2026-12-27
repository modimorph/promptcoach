#!/usr/bin/env python3
import argparse
import datetime as dt
import fnmatch
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / "queue"))
import run as qrun  # noqa: E402  (V3a queue: config loader, live probes; read only)

try:
    import tomllib
except ModuleNotFoundError:
    tomllib = None

PS = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
WIN_FACTS = r"C:\cluster\voice-improve\power\win_facts.ps1"


def load_pcfg(path: Path = HERE / "power.toml") -> dict:
    txt = Path(path).read_text()
    return tomllib.loads(txt) if tomllib else qrun._mini_toml(txt)


def _hm(s: str) -> int:
    h, m = map(int, s.split(":"))
    return h * 60 + m


def _age_s(iso: str, now: dt.datetime) -> float:
    import re
    m = re.match(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.\d+)?(Z|[+-]\d\d:\d\d)?$", (iso or "").strip())
    if not m:
        return 1e9
    t = dt.datetime.fromisoformat(m.group(1) + ((m.group(2) or "").replace("Z", "+00:00")))
    if t.tzinfo is None:
        t = t.replace(tzinfo=now.tzinfo)
    return (now - t).total_seconds()


def win_facts(timeout: float = 90) -> dict:
    try:
        r = subprocess.run([PS, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", WIN_FACTS],
                           capture_output=True, text=True, timeout=timeout)
        return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception as e:  # noqa: BLE001
        return {"error": f"win_facts: {type(e).__name__}"}


def tmux_ls() -> dict:
    try:
        r = subprocess.run(["tmux", "ls", "-F", "#{session_name}"], capture_output=True, text=True, timeout=20)
    except FileNotFoundError:
        return {"sessions": [], "note": "tmux not installed"}
    except Exception as e:  # noqa: BLE001
        return {"error": f"tmux: {type(e).__name__}"}
    if r.returncode != 0:
        err = (r.stderr or "").lower()
        if "no server" in err or "no sessions" in err or "error connecting" in err:
            return {"sessions": []}
        return {"error": "tmux ls rc=%d" % r.returncode}
    return {"sessions": [s for s in r.stdout.split() if s]}


def wsl_python_procs() -> dict:
    try:
        r = subprocess.run(["ps", "-eo", "pid=,args="], capture_output=True, text=True, timeout=20)
    except Exception as e:  # noqa: BLE001
        return {"error": f"ps: {type(e).__name__}"}
    me = {os.getpid(), os.getppid()}
    out = []
    for line in r.stdout.splitlines():
        parts = line.split()
        if len(parts) < 2 or int(parts[0]) in me:
            continue
        exe = os.path.basename(parts[1])
        if not exe.startswith("python"):
            continue
        script = next((p for p in parts[2:] if p.endswith(".py") or p.startswith("-m")), "")
        if not script:
            script = os.path.basename(next((p for p in parts[2:] if not p.startswith("-")), ""))
        if script.startswith("-m"):
            i = parts.index(script)
            script = "-m " + (parts[i + 1] if i + 1 < len(parts) else "")
        short = "/".join(Path(script).parts[-2:]) if script.endswith(".py") else script
        out.append({"pid": int(parts[0]), "short": short})
    return {"procs": out}


def live_flag_only(cfg: dict, window_s: float, now_ts: float | None = None) -> tuple[bool, str]:
    ff = cfg.get("live", {}).get("flag_file")
    if not ff or not Path(ff).exists():
        return False, "no live.flag"
    age = (now_ts or time.time()) - Path(ff).stat().st_mtime
    return (age <= window_s), f"live.flag {age:.0f}s old"


def gather(cfg: dict, pcfg: dict, state: dict, now: dt.datetime | None = None, probes: dict | None = None) -> dict:
    probes = probes or {}
    now = now or dt.datetime.now(qrun.tz(cfg))
    c = pcfg["checks"]
    live = probes["live"]() if "live" in probes else live_flag_only(cfg, c["live_quiet_s"])
    idle = {}
    try:
        idle = json.loads(Path(c["idle_file"]).read_text())
    except Exception:  # noqa: BLE001
        idle = {}
    return {
        "cfg": cfg, "pcfg": pcfg, "state": state, "now": now, "real_now": dt.datetime.now(qrun.tz(cfg)),
        "win": probes["win"]() if "win" in probes else win_facts(),
        "tmux": probes["tmux"]() if "tmux" in probes else tmux_ls(),
        "wsl": probes["wsl"]() if "wsl" in probes else wsl_python_procs(),
        "live": live, "idle": idle,
    }


def c1_enabled(x):
    s = x["cfg"].get("shutdown", {})
    if s.get("enabled") is not True:
        return False, f"[shutdown] enabled = {s.get('enabled')!r} (true only after the supervised test)"
    if not str(s.get("approved_by", "")).strip():
        return False, "[shutdown] approved_by is empty"
    return True, f"enabled = true, approved_by = {s['approved_by']}"


def c2_overrun(x):
    o = (x["state"] or {}).get("overrun") or {}
    if not o.get("entered"):
        return False, "this run did not enter overrun (a run that ends before 23:50 never shuts down)"
    end = x["cfg"]["window"]["end"]
    m = x["now"].hour * 60 + x["now"].minute
    if _hm(end) > m >= 12 * 60:
        return False, f"overrun flag set but now {x['now']:%H:%M} is before window end {end}"
    return True, f"overrun entered at {o.get('at', '?')}, now {x['now']:%H:%M}"


def c3_time(x):
    c = x["pcfg"]["checks"]
    a, b = _hm(c["window_start"]), _hm(c["window_end"])
    m = x["now"].hour * 60 + x["now"].minute
    ok = m >= a or m < b
    return ok, f"now {x['now']:%H:%M}, allowed {c['window_start']}-{c['window_end']}"


def c4_no_live(x):
    seen, why = x["live"]
    q = x["pcfg"]["checks"]["live_quiet_s"]
    return (not seen), (f"voice-live used in the last {q // 60} min: {why}" if seen else f"no voice-live use in {q // 60} min ({why})")


def c5_no_gpu_job(x):
    w = x["win"]
    if w.get("error") or "gpu" not in w:
        return False, f"cannot read GPU facts ({w.get('error', 'no gpu field')})"
    try:
        used = float(str(w["gpu"]).split(",")[0])
    except ValueError:
        return False, f"cannot parse nvidia-smi '{w['gpu']}'"
    own = float(x["cfg"]["guard"].get("own_mb", 0))
    lim = float(x["pcfg"]["checks"]["gpu_extra_mb"])
    extra = used - own
    known_w = x["pcfg"]["checks"]["known_win_procs"]
    odd = [f"{p['name']}:{p['short'] or '?'}" for p in w.get("procs", [])
           if p["name"] in ("python.exe", "pythonw.exe", "llama-server.exe", "ffmpeg.exe", "blender.exe")
           and not any(k in (p["short"] or "") for k in known_w)]
    wsl = x["wsl"]
    if wsl.get("error"):
        return False, f"cannot list WSL processes ({wsl['error']})"
    known_l = x["pcfg"]["checks"]["known_wsl_procs"]
    odd += [f"wsl:{p['short'] or 'python'}" for p in wsl.get("procs", []) if not any(k in p["short"] for k in known_l)]
    parts = [f"GPU used {used:.0f} MB, serving baseline {own:.0f} MB, extra {extra:.0f} MB (limit {lim:.0f})"]
    if odd:
        parts.append("unknown processes: " + ", ".join(sorted(set(odd))))
    return (extra < lim and not odd), "; ".join(parts)


def c6_tmux(x):
    t = x["tmux"]
    if t.get("error"):
        return False, f"cannot read tmux ({t['error']})"
    s = t.get("sessions", [])
    return (not s), (f"tmux sessions: {', '.join(s)}" if s else "no tmux session (read only, nothing stopped)")


def c7_tasks(x):
    w = x["win"]
    if w.get("error") or "tasks_running" not in w:
        return False, f"cannot read scheduled tasks ({w.get('error', 'no field')})"
    allow = x["pcfg"]["checks"]["allowed_tasks"]
    bad = [t for t in w["tasks_running"] if not any(fnmatch.fnmatch(t, a) for a in allow)]
    return (not bad), (f"other tasks running: {', '.join(bad)}" if bad else f"running tasks all allowed ({len(w['tasks_running'])})")


def c8_no_user(x):
    w, c = x["win"], x["pcfg"]["checks"]
    now = x.get("real_now") or x["now"]
    if w.get("error"):
        return False, f"cannot read SSH/console facts ({w['error']})"
    why = []
    q = c["ssh_quiet_s"]
    new_sshd = [p for p in w.get("procs", []) if p["name"] == "sshd.exe" and _age_s(p.get("started", ""), now) < q]
    new_kids = [p for p in w.get("ssh_children", []) if _age_s(p.get("started", ""), now) < q]
    acc = int(w.get("ssh_accepts_10m", -1))
    ssh_bad = bool(new_sshd or new_kids or acc > 0)
    why.append(f"SSH last {q // 60} min: {len(new_sshd)} new sshd, {len(new_kids)} new commands, "
               f"{acc if acc >= 0 else 'unreadable'} logins")
    idle, cq = x.get("idle") or {}, c["console_quiet_s"]
    user = (w.get("console_user") or "").strip()
    fresh = idle and _age_s(idle.get("ts", ""), now) < c["idle_file_max_age_s"]
    if fresh:
        con_bad = float(idle.get("idle_s", 0)) < cq
        why.append(f"console input idle {float(idle.get('idle_s', 0)):.0f} s (need {cq})")
    elif not user:
        con_bad = False
        why.append("no console user logged on")
    elif int(w.get("logonui", 0)) > 0:
        con_bad = False
        why.append("console locked (LogonUI)")
    else:
        con_bad = True
        why.append("console unlocked and no fresh idle data (voice-improve-idle not writing)")
    return (not ssh_bad and not con_bad), "; ".join(why)


CHECKS = [
    ("1 shutdown enabled", c1_enabled),
    ("2 run entered overrun", c2_overrun),
    ("3 time 23:50-08:00", c3_time),
    ("4 no voice-live use 15 min", c4_no_live),
    ("5 no other GPU job", c5_no_gpu_job),
    ("6 no tmux job", c6_tmux),
    ("7 no other running task", c7_tasks),
    ("8 no SSH or console user", c8_no_user),
]


def run_all(ctx: dict) -> list[dict]:
    out = []
    for name, fn in CHECKS:
        try:
            ok, why = fn(ctx)
        except Exception as e:  # noqa: BLE001  a crashing check fails closed
            ok, why = False, f"check crashed: {type(e).__name__}: {e}"
        out.append({"check": name, "ok": bool(ok), "why": why})
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state")
    ap.add_argument("--config")
    a = ap.parse_args(argv)
    cfg = qrun.load_config(a.config)
    state = json.loads(Path(a.state).read_text()) if a.state else {}
    res = run_all(gather(cfg, load_pcfg(), state))
    print(json.dumps(res, indent=1))
    return 0 if all(r["ok"] for r in res) else 1


if __name__ == "__main__":
    sys.exit(main())
