#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime as dt
import fcntl
import glob
import json
import os
import re
import signal
import collections
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:
    tomllib = None


def _strip_comment(raw: str) -> str:
    q = False
    for i, c in enumerate(raw):
        if c == '"':
            q = not q
        elif c == "#" and not q:
            return raw[:i]
    return raw


def _mini_toml(text: str) -> dict:
    root: dict = {}
    cur = root

    def val(s: str):
        s = s.strip()
        if s in ("true", "false"):
            return s == "true"
        if s.startswith("["):
            return json.loads(s)
        if s.startswith('"'):
            return json.loads(s)
        return float(s) if "." in s else int(s)

    for raw in text.splitlines():
        line = _strip_comment(raw)
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[["):
            cur = {}
            root.setdefault(line[2:-2].strip(), []).append(cur)
        elif line.startswith("["):
            cur = root.setdefault(line[1:-1].strip(), {})
        else:
            k, v = line.split("=", 1)
            cur[k.strip()] = val(v)
    return root


def load_config(path: str | None = None) -> dict:
    p = Path(path or os.environ.get("VI_CONFIG") or Path(__file__).resolve().parent.parent / "config.toml")
    cfg = tomllib.loads(p.read_text()) if tomllib else _mini_toml(p.read_text())
    cfg["_path"] = str(p)
    return cfg


def _vu(cfg: dict):
    import voice_unload as VU
    vu = dict(VU.DEFAULTS, **cfg.get("voice_unload", {}))
    vu["flag_file"] = cfg.get("live", {}).get("flag_file", "")
    vu["_config"] = cfg.get("_path", "")
    return VU, vu


def voice_unload_before(cfg: dict, name: str, dry: bool, log) -> None:
    vcfg = cfg.get("voice_unload", {})
    if not vcfg.get("enabled") or name not in vcfg.get("stages", []):
        return
    try:
        VU, vu = _vu(cfg)
        if dry:
            log(f"voice_unload: dry run, would unload before {name} if live.flag is {vu['quiet_min']} min quiet (now {VU.flag_age(vu):.0f} s)")
            return
        log(f"voice_unload before {name}: {VU.unload(vu)}")
    except Exception as e:  # noqa: BLE001
        log(f"voice_unload before {name} failed (ignored): {type(e).__name__}: {e}")


def voice_reload(cfg: dict, dry: bool, log, reason: str) -> None:
    try:
        VU, vu = _vu(cfg)
        if dry:
            log(f"voice_reload ({reason}): dry run, would reload if unloaded (unloaded={bool(VU.read_state(vu).get('unloaded'))})")
            return
        log(f"voice_reload ({reason}): {VU.reload(vu, if_unloaded=True, reason=reason)}")
    except Exception as e:  # noqa: BLE001
        log(f"voice_reload ({reason}) failed: {type(e).__name__}: {e}")


def P(s: str) -> Path:
    return Path(os.path.expanduser(s))


def tz(cfg: dict):
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(cfg["slot"].get("tz", "Europe/Istanbul"))
    except Exception:
        return dt.timezone(dt.timedelta(hours=3))


def hm(now: dt.datetime, s: str) -> dt.datetime:
    h, m = map(int, s.split(":"))
    return now.replace(hour=h, minute=m, second=0, microsecond=0)


def soft_mode(cfg: dict) -> bool:
    return bool(cfg.get("mode", {}).get("merged")) and cfg.get("slot", {}).get("mode", "fixed") == "soft"


def stage_deadline(cfg: dict, st: dict, now: dt.datetime, fixed: dt.datetime, cap: dt.datetime | None = None) -> dt.datetime:
    if not soft_mode(cfg):
        return fixed
    hard = hm(now, cfg["slot"]["wrap_start"])
    if cap is not None:
        hard = min(hard, cap)
    if st.get("budget_min"):
        return min(now + dt.timedelta(minutes=float(st["budget_min"])), hard)
    return hard


def anchor_cap(stages: list[dict], idx: int, done: dict, now: dt.datetime, kind: str) -> dt.datetime | None:
    caps = [hm(now, s["start_by"]) for s in stages[idx + 1:] if s.get("start_by") and s["name"] not in done]
    if kind == "coach":
        caps = [c for c in caps if c > now]
    return min(caps) if caps else None


class Clock:

    def __init__(self, cfg: dict, fake_start: str | None = None):
        self.tz = tz(cfg)
        self.fake = None
        if fake_start:
            self.fake = hm(dt.datetime.now(self.tz), fake_start)

    def now(self) -> dt.datetime:
        return self.fake if self.fake else dt.datetime.now(self.tz)

    def sleep(self, s: float):
        if self.fake:
            self.fake += dt.timedelta(seconds=s)
        else:
            time.sleep(s)


class DeadlineExceeded(RuntimeError):
    pass


class Locked(RuntimeError):
    pass


def procs_default() -> list[str]:
    out = subprocess.run(["ps", "-eo", "args"], capture_output=True, text=True, timeout=20).stdout
    me = str(os.getpid())
    return [l for l in out.splitlines()[1:] if me not in l]


def check_no_coach_process(cfg: dict, procs=procs_default) -> tuple[bool, str]:
    pats = cfg["guard"]["process_patterns"]
    me = Path(__file__).name
    for line in procs():
        if me in line or "pytest" in line:
            continue
        for p in pats:
            if p in line:
                return False, f"coach process running (pattern '{p}')"
    return True, "no coach/asrlab process"


def flock_held(path: str) -> bool:
    p = P(path)
    if not p.exists():
        return False
    f = open(p, "a+")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(f, fcntl.LOCK_UN)
        return False
    except OSError:
        return True
    finally:
        f.close()


def pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def check_coach_locks(cfg: dict, now_ts: float | None = None) -> tuple[bool, str]:
    g = cfg["guard"]
    now_ts = now_ts or time.time()
    if g.get("coach_asr_lock") and flock_held(g["coach_asr_lock"]):
        return False, "coach ASR nightly holds its flock"
    for lk in glob.glob(str(P(g["coach_state_dir"]) / "runs" / "*" / "lock")):
        try:
            age = now_ts - os.stat(lk).st_mtime
            pid = int(Path(lk).read_text() or 0)
        except Exception:
            continue
        if pid and pid_alive(pid) and age < 6 * 3600:
            return False, f"coach run lock live (pid {pid}, {Path(lk).parent.name})"
    return True, "no coach lock"


def load_gpuguard(path: str):
    import importlib.util
    spec = importlib.util.spec_from_file_location("gpuguard", P(path))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def smi_sample(cfg: dict):
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,utilization.gpu", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True, timeout=30).stdout.split(",")
    used, util = int(out[0]), int(out[1])
    for u in cfg["guard"].get("comfy_urls", []):
        try:
            q = json.loads(urllib.request.urlopen(u + "/queue", timeout=2).read())
            if q.get("queue_running") or q.get("queue_pending"):
                util = max(util, 100)
        except Exception:
            pass
    return used, util, int(cfg["guard"].get("own_mb", 0)), False


def check_gpuguard(cfg: dict, now: dt.datetime, sampler=None, gg=None, sleep=time.sleep) -> tuple[bool, str]:
    g = cfg["guard"]
    try:
        gg = gg or load_gpuguard(g["gpuguard"])
    except Exception as e:
        return False, f"gpuguard not loadable: {type(e).__name__}"
    own = {g.get("own_owner", "voice-improve").lower()} | {str(o).lower() for o in g.get("own_owners", [])}
    fr = [r for r in gg.active_reservations(now, P(g["reservations_dir"])) if str(r.get("owner", "")).lower() not in own]
    if fr:
        return False, "reserved by " + ",".join(str(r.get("owner")) for r in fr)
    sampler = sampler or (lambda: smi_sample(cfg))
    got = []
    for i in range(gg.CHECKS):
        got.append(sampler())
        if i < gg.CHECKS - 1:
            sleep(gg.GAP_S)
    bad, why = gg.judge(got)
    return (not bad), why


def gpu_gate(cfg: dict, now: dt.datetime, deadline: dt.datetime, skip_coach: bool = False, **kw) -> list[tuple[str, bool, str]]:
    res = []
    if now >= deadline:
        return [("deadline", False, f"{now:%H:%M} is not before {deadline:%H:%M}")]
    res.append(("deadline", True, f"{now:%H:%M} before {deadline:%H:%M}"))
    checks = [("coach_process", lambda: check_no_coach_process(cfg, kw.get("procs", procs_default))),
              ("coach_locks", lambda: check_coach_locks(cfg)),
              ("gpuguard", lambda: check_gpuguard(cfg, now, sampler=kw.get("sampler"), gg=kw.get("gg"),
                                                  sleep=kw.get("sleep", time.sleep)))]
    if skip_coach:
        checks = [c for c in checks if c[0] == "gpuguard"]
    for name, fn in checks:
        ok, why = fn()
        res.append((name, ok, why))
        if not ok:
            break
    return res


def _get_json(url: str, timeout: float = 3):
    return json.loads(urllib.request.urlopen(url, timeout=timeout).read())


def live_seen(cfg: dict, now_ts: float | None = None, getter=_get_json) -> tuple[bool, str]:
    L = cfg["live"]
    win = float(L["idle_window_s"])
    now_ts = now_ts or time.time()
    ff = L.get("flag_file")
    if ff and P(ff).exists():
        age = now_ts - P(ff).stat().st_mtime
        if age <= win:
            return True, f"flag file {age:.0f}s old"
    if L.get("rw_slots_url"):
        try:
            slots = getter(L["rw_slots_url"])
            if any(s.get("is_processing") for s in slots):
                return True, "rewriter slot busy"
        except Exception:
            pass
    if L.get("tts_health_url"):
        try:
            h = getter(L["tts_health_url"])
            if float(h.get("idle_s", 1e9)) <= win:
                return True, f"tts idle_s {h['idle_s']}"
        except Exception:
            pass
    return False, "no live signal"


class Pauser:

    def __init__(self, cfg: dict, clock: Clock, log, deadline: dt.datetime, state: dict, live=None):
        self.cfg, self.clock, self.log, self.deadline, self.state = cfg, clock, log, deadline, state
        self.live = live or (lambda: live_seen(cfg))
        self.on_tick = None
        self.extend_cap = None

    def step(self, save=None):
        if self.on_tick:
            self.on_tick(self)
        if self.clock.now() >= self.deadline:
            raise DeadlineExceeded(f"deadline {self.deadline:%H:%M} reached")
        seen, why = self.live()
        if not seen:
            return 0.0
        L = self.cfg["live"]
        t0 = self.clock.now()
        self.log(f"live use ({why}): checkpoint and pause")
        if save:
            save()
        quiet = 0.0
        while quiet < float(L["resume_idle_s"]):
            if self.clock.now() >= self.deadline:
                raise DeadlineExceeded("deadline reached while paused for live use")
            self.clock.sleep(float(L["poll_s"]))
            seen, why = self.live()
            quiet = 0.0 if seen else quiet + float(L["poll_s"])
        lost = (self.clock.now() - t0).total_seconds() / 60
        if self.extend_cap is not None:
            self.deadline = min(self.deadline + dt.timedelta(minutes=lost), self.extend_cap)
        self.state["live_pause_min"] = round(self.state.get("live_pause_min", 0) + lost, 1)
        self.log(f"live quiet for {L['resume_idle_s']}s: resume (paused {lost:.1f} min)")
        return lost


def acquire_lock(run_dir: Path, stale_s: int = 8 * 3600) -> Path:
    lk = run_dir / "lock"
    run_dir.mkdir(parents=True, exist_ok=True)
    try:
        fd = os.open(lk, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return lk
    except FileExistsError:
        age = time.time() - lk.stat().st_mtime
        try:
            pid = int(lk.read_text() or 0)
        except ValueError:
            pid = 0
        if pid and pid_alive(pid) and age < stale_s:
            raise Locked(f"queue run already active (pid {pid})")
        lk.unlink()
        return acquire_lock(run_dir, stale_s)


def save_state(run_dir: Path, state: dict):
    p = run_dir / "state.json"
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1, default=str))
    os.replace(tmp, p)


def expand(cmd: list[str], cfg: dict, py: str, deadline: str | None = None) -> list[str]:
    rep = {"{py}": py, "{root}": str(P(cfg["paths"]["root"])), "{deadline}": deadline or cfg["slot"]["gpu_deadline"]}
    rep["{slot_end}"] = rep["{deadline}"]
    out = []
    for a in cmd:
        for k, v in rep.items():
            a = a.replace(k, v)
        out.append(os.path.expanduser(a) if a.startswith("~/") else a)
    return out


def pick_python(cfg: dict) -> str:
    p = P(cfg["paths"].get("python", ""))
    return str(p) if p.exists() else sys.executable


def run_subprocess(cmd: list[str], pauser: Pauser, cfg: dict, clock: Clock, log, deadline: dt.datetime,
                   tree: bool = False, extra_env: list[str] | None = None, cwd: str | None = None) -> int:
    env = dict(os.environ, VI_LIVE_FLAG=str(cfg["live"].get("flag_file", "")), VI_DEADLINE=deadline.isoformat())
    for kv in extra_env or []:
        k, _, v = kv.partition("=")
        env[k] = os.path.expanduser(v)
    ch = subprocess.Popen(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                          start_new_session=tree, cwd=os.path.expanduser(cwd) if cwd else None)
    tail = collections.deque(maxlen=20)
    reader = threading.Thread(target=lambda: [tail.append(ln.rstrip("\n")) for ln in ch.stdout], daemon=True) if ch.stdout else None
    if reader:
        reader.start()
    stopped = {"v": False}

    def _sig(sig):
        if tree:
            try:
                os.killpg(ch.pid, sig)
            except ProcessLookupError:
                pass
        else:
            os.kill(ch.pid, sig)

    def _stop():
        if not stopped["v"]:
            _sig(signal.SIGSTOP)
            stopped["v"] = True
    try:
        while ch.poll() is None:
            try:
                pauser.step(save=_stop)
                if stopped["v"]:
                    _sig(signal.SIGCONT)
                    stopped["v"] = False
            except DeadlineExceeded:
                if stopped["v"]:
                    _sig(signal.SIGCONT)
                _sig(signal.SIGTERM)
                try:
                    ch.wait(60)
                except subprocess.TimeoutExpired:
                    _sig(signal.SIGKILL)
                raise
            (clock.sleep if clock.fake else time.sleep)(float(cfg["live"]["poll_s"]))
        if reader:
            reader.join(10)
        for line in list(tail):
            log(f"  | {line[:300]}")
        return ch.returncode
    finally:
        if ch.poll() is None:
            _sig(signal.SIGKILL)


def stub_stage(st: dict, clock: Clock, pauser: Pauser, log, minutes: float = 10) -> dict:
    items = int(minutes)
    for i in range(items):
        pauser.step(save=lambda: log("  stub: checkpoint saved"))
        clock.sleep(60)
    return {"stub": True, "items": items}


def make_overrun_tick(cfg: dict, clock: Clock, state: dict, run_dir, log, dry: bool, progress_fn=None):
    def tick(pauser):
        if state.get("overrun_checked"):
            return
        now = clock.now()
        if now < hm(now, cfg["window"].get("overrun_check_at", "23:40")) or now.hour < 12:
            return
        try:
            sys.path.insert(0, str(P(__file__).resolve().parent.parent / "power"))
            import overrun as ov
            import tg_send
            progress = progress_fn() if progress_fn else ov.read_progress(run_dir)
            d = ov.decide(cfg, state, now, progress)
            state["overrun_checked"] = now.isoformat(timespec="seconds")
            log(f"overrun check {now:%H:%M}: action={d['action']} eta={d.get('eta')} left_min={d.get('left_min')}")
            if d["action"] == "overrun":
                ov.mark_overrun(state, now, d["eta"])
                pauser.deadline = max(pauser.deadline, dt.datetime.fromisoformat(d["deadline"]))
                state["overrun"]["stage"] = d["stage"]
            elif d["action"] == "stop_at_end":
                pauser.deadline = min(pauser.deadline, dt.datetime.fromisoformat(d["deadline"])) if pauser.deadline.date() == now.date() else pauser.deadline
            if "msg" in d:
                ok, info = tg_send.send(d["msg"], dry=dry)
                log(f"telegram: {info}")
            save_state(run_dir, state)
        except Exception as e:  # noqa: BLE001
            state["overrun_checked"] = now.isoformat(timespec="seconds")
            log(f"overrun check failed (ignored): {type(e).__name__}: {e}")
    return tick


def run(cfg: dict, clock: Clock, dry: bool = False, period: str | None = None, log=print, probes: dict | None = None,
        stub_minutes: dict | None = None) -> dict:
    probes = probes or {}
    now = clock.now()
    period = period or now.strftime("%Y%m%d")
    root = P(cfg["paths"]["state_dir"])
    run_dir = root / ("dryrun" if dry else "runs") / period
    lines_path = run_dir / "queue.log"

    def _log(msg: str):
        s = f"{clock.now().isoformat(timespec='seconds')} {msg}"
        log(s)
        run_dir.mkdir(parents=True, exist_ok=True)
        with open(lines_path, "a") as f:
            f.write(s + "\n")

    lock = acquire_lock(run_dir)
    try:
        sp = run_dir / "state.json"
        state = json.loads(sp.read_text()) if sp.exists() else {"period": period, "done": {}, "attempts": 0}
        state["attempts"] += 1
        state["dry_run"] = dry
        save_state(run_dir, state)
        gpu_dl = hm(now, cfg["slot"]["gpu_deadline"])
        wrap_start, wrap_end = hm(now, cfg["slot"]["wrap_start"]), hm(now, cfg["slot"]["wrap_end"])
        window_end = hm(now, cfg["window"]["end"])
        _log(f"queue {'DRY RUN ' if dry else ''}period {period}; attempt {state['attempts']}; gpu deadline {gpu_dl:%H:%M}; "
             f"wrap {wrap_start:%H:%M}-{wrap_end:%H:%M}; merged={cfg['mode']['merged']}; overrun_allowed={cfg['window']['overrun_allowed']}; "
             f"shutdown.enabled={cfg['shutdown']['enabled']}")
        py = pick_python(cfg)
        live = probes.get("live")
        halted = False
        for idx, st in enumerate(cfg["stage"]):
            name, kind = st["name"], st["kind"]
            if name in state["done"]:
                _log(f"skip {name} (done)")
                continue
            if kind in ("gpu", "coach"):
                if halted:
                    continue
                soft = soft_mode(cfg)
                hard_end = hm(now, cfg["slot"]["wrap_start"])

                def _cap():
                    return anchor_cap(cfg["stage"], idx, state["done"], clock.now(), kind) if soft else None

                def _no_time(why: str):
                    _log(f"slot skip {name}: {why}")
                    state["done"][name] = {"no_time": True}
                    state.setdefault("slots", []).append({"stage": name, "start": clock.now().isoformat(timespec="minutes"),
                                                          "end": clock.now().isoformat(timespec="minutes"), "why": "no_time"})
                    save_state(run_dir, state)
                cap = _cap()
                min_left = dt.timedelta(minutes=float(cfg["slot"].get("min_stage_min", 2)))
                if cap is not None and cap - clock.now() < min_left:
                    _no_time(f"next slot starts by {cap:%H:%M}")
                    continue
                gate_dl = (min(hard_end, cap) if cap is not None else hard_end) if soft else gpu_dl
                skip_coach = soft or kind == "coach"
                last_block = None
                while True:
                    gate = gpu_gate(cfg, clock.now(), gate_dl, skip_coach=skip_coach, procs=probes.get("procs", procs_default),
                                    sampler=probes.get("sampler"), gg=probes.get("gg"), sleep=clock.sleep)
                    for gname, ok, why in gate:
                        _log(f"check {name}/{gname}: {'ok' if ok else 'BLOCK'} ({why})")
                    if all(ok for _, ok, _ in gate):
                        break
                    if dry and gate[-1][0] != "deadline":
                        _log(f"dry run: guard would block {name}; going on with the stub")
                        break
                    if gate[-1][0] == "deadline":
                        break
                    last_block = gate[-1][2]
                    _log(f"guard: waiting {cfg['guard']['poll_s']} s ({gate[-1][2]})")
                    clock.sleep(float(cfg["guard"]["poll_s"]))
                if soft and gate[-1][0] == "deadline" and cap is not None and clock.now() < hard_end:
                    _no_time(f"guard blocked until the next slot's start_by {cap:%H:%M}" + (f" (last block: {last_block})" if last_block else ""))
                    continue
                if not all(ok for _, ok, _ in gate) and not (dry and gate[-1][0] != "deadline"):
                    state["stopped"] = f"{name}: " + "; ".join(f"{n}: {w}" for n, ok, w in gate if not ok) + (f"; last guard block: {last_block}" if last_block else "")
                    _log(f"stop before {name}: {state['stopped']}")
                    halted = True
                    save_state(run_dir, state)
                    continue
                cap = _cap()
                if cap is not None and cap - clock.now() < min_left:
                    _no_time(f"next slot starts by {cap:%H:%M}")
                    continue
                st_dl = stage_deadline(cfg, st, clock.now(), gpu_dl, cap)
                pauser = Pauser(cfg, clock, _log, st_dl, state, live=live)
                if soft:
                    pauser.extend_cap = min(hard_end, cap) if cap is not None else hard_end
                slot_start = clock.now()
                pauser.on_tick = make_overrun_tick(cfg, clock, state, run_dir, _log, dry, probes.get("progress"))
                voice_unload_before(cfg, name, dry, _log)
                t0 = time.time()
                _log(f"start {name}")
                try:
                    if dry:
                        res = stub_stage(st, clock, pauser, _log, (stub_minutes or {}).get(name, 10))
                    else:
                        cmd = expand(st["cmd"], cfg, py)
                        script = next((a for a in cmd if a.endswith(".py")), None)
                        if script and not Path(script).exists():
                            _log(f"pending {name}: {script} does not exist yet (not a failure)")
                            state["done"][name] = {"pending": "script missing", "sec": 0}
                            save_state(run_dir, state)
                            continue
                        cmd = expand(st["cmd"], cfg, py, f"{st_dl:%H:%M}") if soft else cmd
                        rc = run_subprocess(cmd, pauser, cfg, clock, _log, st_dl, tree=bool(st.get("tree")) or kind == "coach",
                                            extra_env=st.get("env"), cwd=st.get("cwd"))
                        if rc != 0:
                            raise RuntimeError(f"{name} exit code {rc}")
                        res = {"rc": 0}
                except DeadlineExceeded as e:
                    if soft and clock.now() < hard_end:
                        _log(f"slot end {name}: budget spent ({e})")
                        state["done"][name] = {"budget_end": True}
                        state.setdefault("slots", []).append({"stage": name, "start": slot_start.isoformat(timespec="minutes"),
                                                              "end": clock.now().isoformat(timespec="minutes"), "why": "budget"})
                        save_state(run_dir, state)
                        continue
                    state["stopped"] = f"{name}: {e}"
                    _log(f"stop {name}: {e}")
                    if (state.get("overrun") or {}).get("entered"):
                        try:
                            sys.path.insert(0, str(P(__file__).resolve().parent.parent / "power"))
                            import overrun as ov
                            import tg_send
                            _log("telegram: " + tg_send.send(ov.hard_stop_msg(name, clock.now()), dry=dry)[1])
                        except Exception as e2:  # noqa: BLE001
                            _log(f"hard stop telegram failed (ignored): {type(e2).__name__}")
                    halted = True
                    save_state(run_dir, state)
                    continue
                except Exception as e:
                    state.setdefault("errors", []).append({"stage": name, "error": f"{type(e).__name__}: {e}"[:400]})
                    _log(f"FAIL {name}: {type(e).__name__}: {e}\n{traceback.format_exc(limit=2)}")
                    if soft or kind == "coach":
                        state["done"][name] = {"failed": True, "error": f"{type(e).__name__}"}
                        state.setdefault("slots", []).append({"stage": name, "start": slot_start.isoformat(timespec="minutes"),
                                                              "end": clock.now().isoformat(timespec="minutes"), "why": "failed"})
                        save_state(run_dir, state)
                        continue
                    save_state(run_dir, state)
                    raise
                state["done"][name] = {"sec": round(time.time() - t0, 1), **res}
                state.setdefault("slots", []).append({"stage": name, "start": slot_start.isoformat(timespec="minutes"),
                                                      "end": clock.now().isoformat(timespec="minutes"), "why": "done"})
                _log(f"done {name}")
                save_state(run_dir, state)
            elif kind == "voice_reload":
                voice_reload(cfg, dry, _log, "end of GPU stages")
                state["done"][name] = {}
                save_state(run_dir, state)
            elif kind == "wait":
                if clock.now() > wrap_end:
                    _log(f"wait: {clock.now():%H:%M} is after the wrap end; no wrap tonight")
                    state["done"][name] = {"late": True}
                    state["no_wrap"] = True
                    save_state(run_dir, state)
                    continue
                while clock.now() < wrap_start:
                    clock.sleep(min(60.0, (wrap_start - clock.now()).total_seconds()) or 1)
                _log(f"wait done at {clock.now():%H:%M}")
                state["done"][name] = {}
                save_state(run_dir, state)
            elif kind == "wrap":
                if state.get("no_wrap") or clock.now() >= wrap_end:
                    _log("wrap skipped: past the wrap end")
                    state["done"][name] = {"skipped": True}
                    save_state(run_dir, state)
                    continue
                _log(f"start {name} (CPU only)")
                if dry:
                    clock.sleep(60)
                    res = {"stub": True}
                else:
                    cmd = expand(st["cmd"], cfg, py)
                    script = next((a for a in cmd if a.endswith(".py")), None)
                    if script and not Path(script).exists():
                        _log(f"pending {name}: {script} does not exist yet (not a failure)")
                        state["done"][name] = {"pending": "script missing"}
                        save_state(run_dir, state)
                        continue
                    r = subprocess.run(cmd, capture_output=True, text=True, timeout=max(60, int((wrap_end - clock.now()).total_seconds())))
                    for line in (r.stdout + r.stderr).splitlines()[-10:]:
                        _log(f"  | {line[:300]}")
                    if r.returncode != 0:
                        raise RuntimeError(f"{name} exit code {r.returncode}")
                    res = {"rc": 0}
                state["done"][name] = res
                _log(f"done {name}")
                save_state(run_dir, state)
            else:
                raise ValueError(f"unknown stage kind {kind}")
        if halted:
            return state
        state["finished"] = True
        _log("queue finished")
        save_state(run_dir, state)
        return state
    finally:
        if not dry:
            voice_reload(cfg, dry, _log, "queue exit")
        lock.unlink(missing_ok=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--fake-start", default=None, help="HH:MM fake clock start (dry run default 18:00)")
    ap.add_argument("--period")
    ap.add_argument("--ignore-live", action="store_true", help="dry run only: do not pause for live use")
    a = ap.parse_args(argv)
    cfg = load_config(a.config)
    clock = Clock(cfg, a.fake_start or ("18:00" if a.dry_run else None))
    try:
        probes = {"live": (lambda: (False, "ignored (dry run)"))} if (a.dry_run and a.ignore_live) else None
        st = run(cfg, clock, dry=a.dry_run, period=a.period, probes=probes)
    except Locked as e:
        print(f"locked: {e}")
        return 3
    except Exception:
        return 5
    return 0 if st.get("finished") else 4


if __name__ == "__main__":
    sys.exit(main())
