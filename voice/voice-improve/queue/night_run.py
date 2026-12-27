#!/usr/bin/env python3
from __future__ import annotations

import argparse
import collections
import datetime as dt
import fcntl
import importlib.util
import json
import os
import signal
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
TERMINAL = {"done", "failed", "skipped"}


def _load_queue():
    spec = importlib.util.spec_from_file_location("vi_queue_run", HERE / "run.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


Q = _load_queue()


def night_time(cfg: dict, s: str, ref: dt.datetime) -> dt.datetime:
    tz = Q.tz(cfg)
    day = dt.datetime.strptime(cfg["night"]["id"], "%Y%m%d").replace(tzinfo=tz)
    h, m = map(int, s.split(":"))
    t = day.replace(hour=h, minute=m)
    if h < 12:
        t += dt.timedelta(days=1)
    return t


def free_mb() -> int | None:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=30).stdout
        return sum(int(x) for x in out.split())
    except Exception:  # noqa: BLE001
        return None


class Night:
    def __init__(self, cfg: dict, dry: bool = False):
        self.cfg, self.dry = cfg, dry
        self.n = cfg["night"]
        self.clock = Q.Clock(cfg)
        self.state_p = Path(self.n["state"])
        self.state_p.parent.mkdir(parents=True, exist_ok=True)
        self.out = Path(self.n["out_dir"])
        self.out.mkdir(parents=True, exist_ok=True)
        self.state = json.loads(self.state_p.read_text()) if self.state_p.exists() else {"night": self.n["id"], "stages": {}, "runs": 0}
        self.state["runs"] = self.state.get("runs", 0) + 1
        for st in cfg["nstage"]:
            self.state["stages"].setdefault(st["name"], {"state": "pending", "attempts": 0, "vram_blocks": 0})
        self.hard_end = night_time(cfg, self.n["hard_end"], self.clock.now())
        self.give_up = night_time(cfg, self.n.get("missing_give_up", self.n["hard_end"]), self.clock.now())
        self.save()

    def log(self, msg: str):
        s = f"{self.clock.now().isoformat(timespec='seconds')} {msg}"
        print(s, flush=True)
        with open(self.n["log"], "a") as f:
            f.write(s + "\n")

    def stage_line(self, name: str, state: str, start: str = "-", end: str = "-", evidence: str = "-"):
        line = f"STAGE|{name}|{state}|{start}|{end}|{evidence}"
        with open(self.n["stage_log"], "a") as f:
            f.write(line + "\n")
        self.log(line)

    def save(self):
        tmp = self.state_p.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=1, default=str))
        os.replace(tmp, self.state_p)

    def now_iso(self) -> str:
        return self.clock.now().isoformat(timespec="seconds")

    def vu(self):
        sys.path.insert(0, str(HERE))
        import voice_unload as VU
        return VU, VU.load(self.cfg["_path"])

    def unload_voice(self):
        if self.dry:
            self.log("voice: dry run, no unload")
            return
        try:
            VU, vu = self.vu()
            st = VU.read_state(vu)
            if st.get("unloaded"):
                return
            if st.get("emergency_reload_at") and st.get("night") == dt.date.today().isoformat() and not self.state.get("voice_emergency_seen"):
                if st.get("emergency_reload_at", "") < self.state.setdefault("started", self.now_iso()):
                    st.pop("emergency_reload_at", None)
                    VU.write_state(vu, st)
                    self.log("voice: cleared the 18:01 emergency mark (old doorbell, bare connect); unload allowed")
                else:
                    self.state["voice_emergency_seen"] = True
            r = VU.unload(vu, force_quiet_min=float(self.n.get("unload_quiet_min", 10)))
            self.log(f"voice: unload -> {r}")
            self.state.setdefault("voice", []).append({"at": self.now_iso(), "unload": r})
            self.save()
        except Exception as e:  # noqa: BLE001
            self.log(f"voice: unload failed (ignored): {type(e).__name__}: {e}")

    def reload_voice(self, reason: str):
        if self.dry:
            self.log(f"voice: dry run, no reload ({reason})")
            return
        try:
            VU, vu = self.vu()
            r = VU.reload(vu, if_unloaded=True, reason=reason)
            self.log(f"voice: reload ({reason}) -> {r}")
            self.state.setdefault("voice", []).append({"at": self.now_iso(), "reload": r, "reason": reason})
            self.save()
        except Exception as e:  # noqa: BLE001
            self.log(f"voice: reload failed: {type(e).__name__}: {e}")

    def build_cmd(self, st: dict, deadline: dt.datetime) -> list[str]:
        cmd = [os.path.expanduser(a) if a.startswith("~/") else a for a in st["cmd"]]
        now = self.clock.now()
        if st.get("deadline_arg") and deadline.date() == now.date():
            cmd += [st["deadline_arg"], f"{deadline:%H:%M}"]
        if st.get("deadline_iso"):
            cmd += [st["deadline_iso"], deadline.isoformat(timespec="seconds")]
        return cmd

    def wait_vram(self, need: int) -> tuple[bool, int | None]:
        if need <= 0 or self.dry:
            return True, free_mb()
        t_end = time.time() + 60 * float(self.n.get("vram_wait_min", 15))
        while True:
            f = free_mb()
            if f is not None and f >= need:
                return True, f
            if time.time() >= t_end or self.clock.now() >= self.hard_end:
                return False, f
            self.log(f"vram: free {f} MB < need {need} MB, waiting 30 s")
            time.sleep(30)

    def run_child(self, cmd: list[str], st: dict, deadline: dt.datetime, out_file: Path) -> int:
        env = dict(os.environ, VI_LIVE_FLAG=str(self.cfg["live"].get("flag_file", "")), VI_DEADLINE=deadline.isoformat())
        for kv in st.get("env", []):
            k, _, v = kv.partition("=")
            env[k] = os.path.expanduser(v)
        pauser = Q.Pauser(self.cfg, self.clock, self.log, deadline, self.state)
        pauser.extend_cap = self.hard_end
        with open(out_file, "a") as fo:
            fo.write(f"\n===== {self.now_iso()} {' '.join(cmd)}\n")
            fo.flush()
            ch = subprocess.Popen(cmd, env=env, stdout=fo, stderr=subprocess.STDOUT, text=True, start_new_session=True,
                                  cwd=os.path.expanduser(st["cwd"]) if st.get("cwd") else None)
            stopped = False

            def sig(s):
                try:
                    os.killpg(ch.pid, s)
                except ProcessLookupError:
                    pass
            try:
                while ch.poll() is None:
                    try:
                        def _stop():
                            nonlocal stopped
                            if not stopped:
                                sig(signal.SIGSTOP)
                                stopped = True
                        pauser.step(save=_stop)
                        if stopped:
                            sig(signal.SIGCONT)
                            stopped = False
                    except Q.DeadlineExceeded:
                        if stopped:
                            sig(signal.SIGCONT)
                        sig(signal.SIGTERM)
                        try:
                            ch.wait(60)
                        except subprocess.TimeoutExpired:
                            sig(signal.SIGKILL)
                        raise
                    time.sleep(float(self.cfg["live"]["poll_s"]))
                return ch.returncode
            finally:
                if ch.poll() is None:
                    sig(signal.SIGKILL)

    def tail(self, p: Path, n: int = 6) -> list[str]:
        try:
            return [ln[:240] for ln in p.read_text(errors="replace").splitlines()[-n:]]
        except OSError:
            return []

    def run_stage(self, st: dict) -> str:
        name = st["name"]
        s = self.state["stages"][name]
        script = next((os.path.expanduser(a) for a in st["cmd"] if a.endswith(".py")), None)
        if script and not Path(script).exists():
            if self.clock.now() >= self.give_up:
                s.update(state="skipped", why="script missing at give-up time")
                self.stage_line(name, "skipped", evidence=script)
            elif s["state"] != "missing":
                s.update(state="missing")
                self.stage_line(name, "missing", evidence=script)
            self.save()
            return s["state"]
        if s["attempts"] >= int(st.get("max_attempts", 3)):
            s["state"] = "failed"
            self.save()
            return "failed"
        out_file = self.out / f"{name}.out"
        lockf = open(self.n["gpu_lock"], "a+")
        t_lock = time.time() + 60 * float(self.n.get("gpu_lock_wait_min", 25))
        while True:
            try:
                fcntl.flock(lockf, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.time() >= t_lock:
                    lockf.close()
                    s["state"] = "retry"
                    self.stage_line(name, "lock_busy", evidence=self.n["gpu_lock"])
                    self.save()
                    return "retry"
                time.sleep(15)
        try:
            ok, f = self.wait_vram(int(st.get("need_mb", 0)))
            if not ok:
                s["vram_blocks"] = s.get("vram_blocks", 0) + 1
                if s["vram_blocks"] >= 3:
                    s["attempts"] += 1
                    s["vram_blocks"] = 0
                s["state"] = "blocked_vram"
                self.stage_line(name, "blocked_vram", evidence=f"free_mb={f} need_mb={st.get('need_mb')}")
                self.save()
                return "blocked_vram"
            deadline = min(self.clock.now() + dt.timedelta(minutes=float(st["budget_min"])), self.hard_end)
            cmd = self.build_cmd(st, deadline)
            s["attempts"] += 1
            start = self.now_iso()
            s.update(state="running", start=start, deadline=deadline.isoformat(timespec="seconds"), free_mb_before=f)
            self.save()
            self.stage_line(name, "running", start, "-", str(out_file))
            self.log(f"{name}: attempt {s['attempts']}/{st.get('max_attempts', 3)} free {f} MB deadline {deadline:%H:%M} cmd {' '.join(cmd)}")
            if self.dry:
                rc = 0
                with open(out_file, "a") as fo:
                    fo.write(f"dry run: {' '.join(cmd)}\n")
            else:
                try:
                    rc = self.run_child(cmd, st, deadline, out_file)
                except Q.DeadlineExceeded as e:
                    rc = None
                    s["why"] = f"budget end: {e}"
            end = self.now_iso()
            s.update(end=end, rc=rc, tail=self.tail(out_file))
            if rc is not None and rc in st.get("ok_rc", [0]):
                s["state"] = "done"
            else:
                s["state"] = "retry" if s["attempts"] < int(st.get("max_attempts", 3)) else "failed"
                s.setdefault("errors", []).append({"attempt": s["attempts"], "rc": rc, "end": end, "tail": s["tail"][-3:]})
            self.save()
            self.stage_line(name, s["state"] if rc is not None else f"{s['state']}(budget_end)", start, end, str(out_file))
            return s["state"]
        finally:
            fcntl.flock(lockf, fcntl.LOCK_UN)
            lockf.close()

    def run(self) -> int:
        self.log(f"night {self.n['id']}: run {self.state['runs']}; hard end {self.hard_end:%F %H:%M}; dry={self.dry}")
        self.stage_line("driver", "alive", self.now_iso(), "-", self.n["log"])
        self.state.setdefault("started", self.now_iso())
        try:
            while self.clock.now() < self.hard_end:
                progressed = False
                for st in self.cfg["nstage"]:
                    if self.clock.now() >= self.hard_end:
                        break
                    s = self.state["stages"][st["name"]]
                    if s["state"] in TERMINAL:
                        continue
                    if st.get("final") and not all(self.state["stages"][o["name"]]["state"] in TERMINAL
                                                   for o in self.cfg["nstage"] if not o.get("final")):
                        continue
                    if s["state"] == "running":
                        s["state"] = "retry"
                    if int(st.get("need_mb", 0)) > 0:
                        self.unload_voice()
                    before = (s["state"], s["attempts"])
                    r = self.run_stage(st)
                    if r in ("done", "failed") or (s["state"], s["attempts"]) != before:
                        progressed = True
                    if r in ("retry",) and not self.dry:
                        time.sleep(float(self.n.get("retry_pause_s", 60)))
                if all(self.state["stages"][st["name"]]["state"] in TERMINAL for st in self.cfg["nstage"]):
                    break
                if not progressed:
                    self.log("pass without progress (only missing or blocked stages): sleep 120 s")
                    time.sleep(1 if self.dry else 120)
                    if self.dry:
                        break
            for st in self.cfg["nstage"]:
                s = self.state["stages"][st["name"]]
                if s["state"] not in TERMINAL:
                    s["state"] = "skipped"
                    s["why"] = "hard end"
                    self.stage_line(st["name"], "skipped", evidence="hard end")
            self.save()
            summary = " ".join(f"{k}={v['state']}" for k, v in self.state["stages"].items())
            self.stage_line("driver", "finished", self.state.get("started", "-"), self.now_iso(), summary)
            return 0
        finally:
            self.reload_voice("night end" if self.clock.now() >= self.hard_end or self.all_terminal() else "driver exit")

    def all_terminal(self) -> bool:
        return all(v["state"] in TERMINAL for v in self.state["stages"].values())


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(HERE.parent / "config.night.toml"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    cfg = Q.load_config(a.config)
    if a.dry_run:
        for k in ("state", "stage_log", "log", "out_dir", "gpu_lock"):
            p = Path(cfg["night"][k])
            cfg["night"][k] = str(p.with_name(p.stem + "-dryrun" + p.suffix))
        Path(cfg["night"]["state"]).unlink(missing_ok=True)
    lock_p =Path(cfg["night"]["state"]).with_suffix(".lock")
    lock_p.parent.mkdir(parents=True, exist_ok=True)
    lk = open(lock_p, "a+")
    try:
        fcntl.flock(lk, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("another night driver holds the lock")
        return 3
    try:
        return Night(cfg, a.dry_run).run()
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        return 5


if __name__ == "__main__":
    sys.exit(main())
