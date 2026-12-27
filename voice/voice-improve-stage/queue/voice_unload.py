#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

PS = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
SCHTASKS = "/mnt/c/Windows/System32/schtasks.exe"
STOP_RW = r"C:\cluster\voice-live\stop_rw.ps1"
STOP_WRITER = r"C:\cluster\stop-writer.ps1"
ASR_PORT = int(os.environ.get("VI_ASR_PORT", "18790"))
ASR_LOOP = "/mnt/c/cluster/voice-live/run_asr.sh"
ASR_SERVER = "asr_server.py"
DEFAULTS = {"enabled": False, "quiet_min": 30, "guard_fresh_s": 120, "reload_by": "23:25", "reload_timeout_s": 240,
            "state_file": "/mnt/c/cluster/voice-improve/state/voice_unload.json",
            "log_file": "/mnt/c/cluster/voice-improve/logs/voice_unload.log",
            "stages": ["rw_cycle", "coach_rewriter", "coach_asr"]}


def load(path: str | None = None) -> dict:
    p = path or os.environ.get("VI_CONFIG") or str(Path(__file__).resolve().parent.parent / "config.toml")
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import run as R
    cfg = R.load_config(p)
    vu = dict(DEFAULTS, **cfg.get("voice_unload", {}))
    vu["flag_file"] = cfg.get("live", {}).get("flag_file", "")
    vu["_config"] = p
    return vu


def say(vu: dict, msg: str) -> None:
    line = f"{dt.datetime.now().astimezone().isoformat(timespec='seconds')} {msg}"
    print(line, flush=True)
    try:
        Path(vu["log_file"]).parent.mkdir(parents=True, exist_ok=True)
        with open(vu["log_file"], "a") as f:
            f.write(line + "\n")
    except OSError:
        pass


def read_state(vu: dict) -> dict:
    try:
        return json.loads(Path(vu["state_file"]).read_text())
    except (OSError, ValueError):
        return {}


def write_state(vu: dict, st: dict) -> None:
    p = Path(vu["state_file"])
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, indent=1, sort_keys=True))
    os.replace(tmp, p)


def flag_age(vu: dict, now: float | None = None) -> float:
    try:
        return (now or time.time()) - os.path.getmtime(vu["flag_file"])
    except OSError:
        return float("inf")


def touch_flag(vu: dict) -> None:
    try:
        Path(vu["flag_file"]).touch()
    except OSError:
        pass


def hm_today(s: str, now: dt.datetime | None = None) -> float:
    now = now or dt.datetime.now()
    h, m = s.split(":")
    t = now.replace(hour=int(h), minute=int(m), second=0, microsecond=0)
    if (now - t).total_seconds() > 12 * 3600:
        t += dt.timedelta(days=1)
    return t.timestamp()


def is_voice_request(c, timeout_s: float = 2.0) -> bool:
    buf = b""
    try:
        c.settimeout(timeout_s)
        while len(buf) < 4096 and b"\r\n\r\n" not in buf:
            chunk = c.recv(4096 - len(buf))
            if not chunk:
                break
            buf += chunk
    except (socket.timeout, OSError):
        pass
    finally:
        try:
            c.close()
        except OSError:
            pass
    if not buf.upper().startswith(b"POST"):
        return False
    head = buf.split(b"\r\n\r\n", 1)[0]
    for line in head.split(b"\r\n")[1:]:
        k, _, v = line.partition(b":")
        if k.strip().lower() == b"x-vl-src" and v.strip().lower() == b"eval":
            return False
    return True


def run(cmd: list[str], timeout: int = 120) -> tuple[int, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).strip()[-300:]
    except Exception as e:  # noqa: BLE001
        return 99, type(e).__name__


def ps_file(path: str) -> tuple[int, str]:
    return run([PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", path])


def gpu_mb() -> int | None:
    rc, out = run(["/mnt/c/Windows/System32/nvidia-smi.exe", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], 30)
    try:
        return int(out.splitlines()[-1].strip())
    except (ValueError, IndexError):
        return None


def pids_matching(needle: str) -> list[int]:
    out = []
    for d in Path("/proc").iterdir():
        if not d.name.isdigit() or int(d.name) == os.getpid():
            continue
        try:
            argv = (d / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue
        if any(a.decode(errors="ignore") == needle or a.decode(errors="ignore").endswith("/" + needle) for a in argv):
            out.append(int(d.name))
    return out


def rw_health() -> bool:
    rc, out = run([PS, "-NoProfile", "-Command",
                   "try { (Invoke-WebRequest -UseBasicParsing http://127.0.0.1:18097/health -TimeoutSec 5).StatusCode } catch { 0 }"], 30)
    return out.strip().endswith("200")


def asr_health() -> bool:
    try:
        return urllib.request.urlopen(f"http://127.0.0.1:{ASR_PORT}/health", timeout=5).status == 200
    except Exception:  # noqa: BLE001
        return False


class PC:

    def stop_rw(self):
        return ps_file(STOP_RW)

    def stop_asr(self):
        run([SCHTASKS, "/end", "/tn", "voice-live-asr"], 60)
        killed = 0
        for needle in (ASR_LOOP, ASR_SERVER):
            for pid in pids_matching(needle):
                try:
                    os.kill(pid, signal.SIGTERM)
                    killed += 1
                except OSError:
                    pass
            time.sleep(2)
        return 0, f"asr pids stopped {killed}"

    def start_rw(self):
        return run([SCHTASKS, "/run", "/tn", "voice-live-rw"], 60)

    def start_asr(self):
        return run([SCHTASKS, "/run", "/tn", "voice-live-asr"], 60)

    def stop_writer(self):
        return ps_file(STOP_WRITER)

    rw_up = staticmethod(rw_health)
    asr_up = staticmethod(asr_health)
    gpu_mb = staticmethod(gpu_mb)


def unload(vu: dict, pc=None, spawn_guard=True, force_quiet_min: float | None = None) -> str:
    pc = pc or PC()
    if not vu["enabled"]:
        return "disabled"
    st = read_state(vu)
    if st.get("unloaded"):
        return "already unloaded"
    if st.get("emergency_reload_at") and st.get("night") == dt.date.today().isoformat():
        return "skipped: emergency reload earlier tonight (voice stays loaded)"
    quiet = force_quiet_min if force_quiet_min is not None else float(vu["quiet_min"])
    age = flag_age(vu)
    if age < quiet * 60:
        say(vu, f"unload skipped: live.flag {age:.0f} s old (< {quiet:.0f} min)")
        return "skipped: live"
    before = pc.gpu_mb()
    t0 = time.time()
    write_state(vu, {"unloaded": True, "at": dt.datetime.now().isoformat(timespec="seconds"), "night": dt.date.today().isoformat(),
                     "gpu_mb_before": before})
    r1 = pc.stop_rw()
    r2 = pc.stop_asr()
    time.sleep(3)
    after = pc.gpu_mb()
    st = read_state(vu)
    st.update(gpu_mb_after=after, unload_s=round(time.time() - t0, 1))
    write_state(vu, st)
    say(vu, f"unloaded: rw rc={r1[0]}, asr {r2[1]}; gpu {before} -> {after} MB in {st['unload_s']} s (live.flag {age:.0f} s old)")
    if spawn_guard:
        err = open(vu["log_file"], "a")
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "guard", "--config", vu["_config"]],
                         stdout=subprocess.DEVNULL, stderr=err, stdin=subprocess.DEVNULL, start_new_session=True)
    return "unloaded"


def reload(vu: dict, pc=None, if_unloaded=True, reason="end", timeout_s: float | None = None, sleep=time.sleep) -> str:
    if if_unloaded and not read_state(vu).get("unloaded"):
        return "not unloaded"
    pc = pc or PC()
    lockp = Path(vu["state_file"]).with_suffix(".lock")
    lockp.parent.mkdir(parents=True, exist_ok=True)
    with open(lockp, "w") as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        st = read_state(vu)
        if if_unloaded and not st.get("unloaded"):
            return "not unloaded"
        st["reloading"] = True
        write_state(vu, st)
        if reason == "end" or not reason.startswith(("emergency", "reload_by", "guard")):
            sleep(3)
        t0 = time.time()
        if not pc.asr_up():
            pc.start_asr()
        if not pc.rw_up():
            pc.start_rw()
        lim = float(timeout_s if timeout_s is not None else vu["reload_timeout_s"])
        rw_ok = asr_ok = False
        while time.time() - t0 < lim:
            rw_ok = rw_ok or pc.rw_up()
            asr_ok = asr_ok or pc.asr_up()
            if rw_ok and asr_ok:
                break
            sleep(2)
        secs = round(time.time() - t0, 1)
        st.update(unloaded=not (rw_ok and asr_ok), reloading=False, reloaded_at=dt.datetime.now().isoformat(timespec="seconds"), reload_s=secs,
                  reload_reason=reason, rw_ok=rw_ok, asr_ok=asr_ok)
        if reason.startswith("emergency"):
            st["emergency_reload_at"] = st["reloaded_at"]
        write_state(vu, st)
        say(vu, f"reload ({reason}): rw={'up' if rw_ok else 'DOWN'} asr={'up' if asr_ok else 'DOWN'} in {secs} s; gpu {pc.gpu_mb()} MB")
        return "reloaded" if rw_ok and asr_ok else "reload incomplete"


def guard(vu: dict, pc=None, poll_s: float = 1.0, max_s: float = 8 * 3600, bind=True) -> str:
    pc = pc or PC()
    srv = None
    if bind:
        try:
            srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            srv.bind(("127.0.0.1", ASR_PORT))
            srv.listen(8)
            srv.settimeout(poll_s)
        except OSError as e:
            say(vu, f"guard: doorbell not bound ({type(e).__name__}); live.flag watch only")
            srv = None
    say(vu, f"guard: watching (pid {os.getpid()}, doorbell {'on' if srv else 'off'})")
    t0, why, ignored = time.time(), None, 0
    try:
        while time.time() - t0 < max_s:
            s = read_state(vu)
            if not s.get("unloaded") or s.get("reloading"):
                return "reloaded elsewhere"
            if srv is not None:
                try:
                    c, _ = srv.accept()
                    if is_voice_request(c):
                        why = "emergency: voice request while unloaded"
                    else:
                        ignored += 1
                        if ignored in (1, 10, 100):
                            say(vu, f"guard: ignored eval request or non-POST connect(s), count {ignored}, on the ASR port")
                except (socket.timeout, OSError):
                    pass
            else:
                time.sleep(poll_s)
            if why is None and flag_age(vu) < float(vu["guard_fresh_s"]):
                why = "emergency: live.flag fresh"
            if why is None and time.time() >= hm_today(vu["reload_by"]):
                why = "reload_by"
            if why:
                break
        why = why or "guard max time"
    finally:
        if srv is not None:
            srv.close()
    if why == "reloaded elsewhere":
        return why
    if why.startswith("emergency"):
        touch_flag(vu)
        rc, _ = pc.stop_writer()
        say(vu, f"guard: {why}: writer stop rc={rc}")
    return reload(vu, pc, if_unloaded=True, reason=why)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["unload", "reload", "status", "guard"])
    ap.add_argument("--config")
    ap.add_argument("--if-unloaded", action="store_true")
    ap.add_argument("--reason", default="end")
    ap.add_argument("--force-quiet-min", type=float, default=None, help="test only: quiet minutes needed instead of quiet_min")
    a = ap.parse_args(argv)
    vu = load(a.config)
    if a.action == "status":
        print(json.dumps({"enabled": vu["enabled"], "flag_age_s": round(flag_age(vu)), **read_state(vu)}, indent=1))
        return 0
    if a.action == "unload":
        print(unload(vu, force_quiet_min=a.force_quiet_min))
        return 0
    if a.action == "reload":
        print(reload(vu, if_unloaded=a.if_unloaded, reason=a.reason))
        return 0
    print(guard(vu))
    return 0


if __name__ == "__main__":
    sys.exit(main())
