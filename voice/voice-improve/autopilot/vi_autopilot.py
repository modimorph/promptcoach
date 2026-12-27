#!/usr/bin/env python3
from __future__ import annotations

import argparse, datetime as dt, fcntl, hashlib, json, os, re, shlex, shutil, subprocess, sys, tarfile, time
from pathlib import Path

HOME = Path.home()
TREE = HOME / "cluster" / "voice-improve"
AP = TREE / "autopilot"
FOLDER = Path("/Users/user/control-room")
BRIEFS_MD = Path(os.environ.get("VI_BRIEFS_MD", str(Path(__file__).resolve().parent / "build-briefs.md")))
BUDGET = FOLDER / ".claude" / "skills" / "controller" / "scripts" / "budget.py"
SEND = FOLDER / "bin" / "tg_send.py"
HEALTH = HOME / ".claude" / "skills" / "cluster-engineer" / "scripts" / "health.py"
CLAUDE_BIN = str(HOME / ".local" / "bin" / "claude")
PY_NEW = "/opt/homebrew/bin/python3"
KILL = TREE / "AUTOPILOT_OFF"
FREEZE_MIN = 17 * 60
START_MIN = 8 * 60
GONOGO_WINDOW = (17 * 60 + 20, 17 * 60 + 50)
MINIFORGE_BIN = str(HOME / "miniforge3" / "bin")
WORK_PATH = f"{MINIFORGE_BIN}:{HOME}/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
MAX_RUNS_PER_DAY = 3
WORKER_TIMEOUT_S = 120 * 60
CHECK_TIMEOUT_S = 30 * 60
EXCLUDE_DIRS = {"data", "state", "reports", "__pycache__", ".pytest_cache", "logs", "capture_data"}
RUNTIME_REL = ("autopilot/runs", "autopilot/snapshots", "autopilot/last_good", "autopilot/state.json", "autopilot/state.tmp",
               "autopilot/.lock", "ops/mic_state", "ops/mic_push.log")
PROTECTED_REL = ("autopilot", "data", "state", "eval/locked", "config.toml", "ops/mic_state", "ops/mic_push.log")
ALLOWED = "Read,Edit,Write,Bash(pytest:*),Bash(python3:*),Bash(ls:*),Bash(grep:*),Bash(date:*),Bash(cat:*),Bash(head:*),Bash(tail:*),Bash(wc:*)"
DENIED = "Bash(git push:*),Bash(git commit:*),Bash(*shutdown*),Bash(*schtasks /end*),Bash(*Stop-ScheduledTask*),Bash(*Stop-Process*),Bash(*taskkill*),Bash(*sudo*)"
TIERS = {"sonnet": 0, "opus": 1}


def load_toml(p: Path) -> dict:
    try:
        import tomllib
        return tomllib.loads(p.read_text())
    except ModuleNotFoundError:
        import importlib.util
        spec = importlib.util.spec_from_file_location("vi_run", TREE / "queue" / "run.py")
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        return m._mini_toml(p.read_text())


def load_state(p: Path = AP / "state.json") -> dict:
    try:
        return json.loads(p.read_text())
    except Exception:
        return {"briefs": {}, "daily": {}}


def save_state(st: dict, p: Path = AP / "state.json"):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp"); tmp.write_text(json.dumps(st, indent=1)); os.replace(tmp, p)


def say(msg: str, log: Path | None = None):
    line = f"{dt.datetime.now().isoformat(timespec='seconds')} {msg}"
    print(line, flush=True)
    if log:
        log.parent.mkdir(parents=True, exist_ok=True)
        with open(log, "a") as f:
            f.write(line + "\n")


def tg(text: str, dry: bool = False) -> str:
    if dry:
        return "dry: " + text[:80]
    try:
        env = dict(os.environ, PA_SESSION_TITLE="voice-improve autopilot")
        r = subprocess.run([PY_NEW, str(SEND), text, "--purpose", "deliverable", "--no-buttons"], capture_output=True, text=True, timeout=120, env=env)
        return f"rc={r.returncode}"
    except Exception as e:
        return f"telegram failed: {type(e).__name__}"


def gate_kill() -> tuple[bool, str]:
    return (not KILL.exists()), ("AUTOPILOT_OFF present" if KILL.exists() else "no kill switch")


def gate_clock(now: dt.datetime) -> tuple[bool, str]:
    m = now.hour * 60 + now.minute
    ok = START_MIN <= m < FREEZE_MIN
    return ok, f"{now:%H:%M} {'inside' if ok else 'outside'} the 08:00-17:00 build window"


def budget_tier() -> str:
    try:
        r = subprocess.run([sys.executable, str(BUDGET), "--json"], capture_output=True, text=True, timeout=60)
        return json.loads(r.stdout).get("tier", "UNKNOWN")
    except Exception:
        return "UNKNOWN"


def pc_up(tries: int = 3, gap_s: int = 20) -> tuple[bool, str]:
    why = "no look"
    for i in range(tries):
        try:
            r = subprocess.run([PY_NEW, str(HEALTH)], capture_output=True, text=True, timeout=180)
            why = "pc not in health output"
            for line in r.stdout.splitlines():
                m = re.match(r"^pc\s+(\w+)", line)
                if m:
                    why = f"pc {m.group(1)}"
                    if m.group(1) != "DOWN":
                        return True, why
        except Exception as e:
            why = f"health failed: {type(e).__name__}"
        if i < tries - 1:
            time.sleep(gap_s)
    return False, why


def effective_model(brief: dict, tier: str, attempt: int) -> tuple[str | None, str]:
    if tier == "RED":
        return None, "RED: no run"
    m = brief.get("model", "sonnet")
    if attempt >= 2:
        m = "opus" if m == "sonnet" else m
    if tier == "AMBER" and m == "opus" and brief.get("kind") not in ("design", "review"):
        return "sonnet", "AMBER: Opus only for design/review, using Sonnet"
    return m, f"{tier}: {m}"


def pick(briefs: list[dict], state: dict) -> tuple[dict | None, str]:
    b = state.get("briefs", {})
    done = {k for k, v in b.items() if v.get("status") == "done"}
    for br in briefs:
        s = b.get(br["id"], {}).get("status", "pending")
        if s in ("done", "parked", "awaiting_deploy"):
            continue
        if br.get("needs_owner"):
            continue
        if any(d not in done for d in br.get("deps", [])):
            continue
        return br, "first ready brief in slot order"
    return None, "nothing ready (all done, parked, waiting on deps or on the user)"


def _walk(root: Path, excl=EXCLUDE_DIRS, skip: set | None = None):
    skip = skip or set()
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in excl and not d.startswith(".pytest") and os.path.join(dp, d) not in skip]
        for f in fn:
            if f.endswith((".pyc", ".DS_Store")) or ".bak" in f or f.startswith("._") or os.path.join(dp, f) in skip:
                continue
            yield Path(dp) / f


def owned_roots(owns: list[str]) -> list[Path]:
    return [Path(os.path.expanduser(o)) for o in owns if o.startswith("~/")]


def manifest(tree: Path, extra: list[Path]) -> dict[str, str]:
    m = {}
    for f in _walk(tree, skip={str(tree / r) for r in RUNTIME_REL}):
        m[str(f)] = hashlib.sha256(f.read_bytes()).hexdigest()
    for r in extra:
        files = [r] if r.is_file() else (list(_walk(r, {"__pycache__"})) if r.is_dir() else [])
        for f in files:
            m[str(f)] = hashlib.sha256(f.read_bytes()).hexdigest()
    return m


def snapshot(tree: Path, extra: list[Path], dest: Path) -> dict[str, str]:
    dest.parent.mkdir(parents=True, exist_ok=True)
    man = manifest(tree, extra)
    with tarfile.open(dest, "w:gz") as t:
        for p in man:
            t.add(p, arcname=p.lstrip("/"))
    return man


def _preserve(p: str, keep: Path | None):
    if keep is None:
        return
    try:
        dst = keep / p.lstrip("/"); dst.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(p, dst)
    except OSError:
        pass


def restore(tgz: Path, man: dict[str, str], tree: Path, extra: list[Path], keep: Path | None = None):
    now = manifest(tree, extra)
    for p in now:
        if p not in man:
            _preserve(p, keep)
            try:
                os.remove(p)
            except OSError:
                pass
    with tarfile.open(tgz) as t:
        for mem in t.getmembers():
            dst = Path("/" + mem.name)
            if str(dst) in man and (not dst.exists() or hashlib.sha256(dst.read_bytes()).hexdigest() != man[str(dst)]):
                if dst.exists():
                    _preserve(str(dst), keep)
                dst.parent.mkdir(parents=True, exist_ok=True)
                f = t.extractfile(mem)
                dst.write_bytes(f.read())


def changed_outside_ownership(before: dict, after: dict, owns: list[str], tree: Path) -> list[str]:
    own_abs = []
    for o in owns:
        own_abs.append(os.path.expanduser(o) if o.startswith("~/") else str(tree / o))
    bad = []
    for p in set(before) | set(after):
        if before.get(p) == after.get(p):
            continue
        if not any(p == o or p.startswith(o.rstrip("/") + "/") for o in own_abs):
            bad.append(p.replace(str(tree) + "/", ""))
    return sorted(bad)


def brief_text(section: str, md: str | None = None) -> str:
    md = md if md is not None else BRIEFS_MD.read_text()
    m = re.search(r"^## " + re.escape(section) + r"\. .*?(?=^---\s*$|^## )", md, re.S | re.M)
    if not m:
        raise KeyError(f"brief section {section} not found")
    return m.group(0).strip()


def rules_block(md: str | None = None) -> str:
    md = md if md is not None else BRIEFS_MD.read_text()
    m = re.search(r"^## Rules block.*?\n+(> \*\*Rules\.\*\*.*?)(?=^---|^## )", md, re.S | re.M)
    return m.group(1).strip() if m else ""


AUTO_BLOCK = ("AUTOPILOT NOTES. You run headless, with no human to ask. Edit only the files under 'You own' (the script diffs every file "
              "and fails the run if anything else changed). Run tests one at a time. No git commit or push, no stopping tasks, no shutdown, "
              "no sudo. Never read eval/locked/. This run is sandboxed: no network and no PC access (no ssh, no scp), and Bash may write only inside the "
              "working folder and the owned folders. Do Mac-side code and unit tests only; mark every PC step 'pending' in your report (rule R4). "
              "Never try to disable or bypass the sandbox. Today's date comes from `date`. The script runs the done-check itself and never trusts your "
              "report. Finish with a report of at most 250 words (paths, results, 'Least confident:'); long output goes to "
              "~/cluster/voice-improve/reports/<phase>.md.")


def build_prompt(brief: dict, md: str | None = None) -> str:
    parts = [brief_text(brief["section"], md), rules_block(md), AUTO_BLOCK]
    if brief.get("note"):
        parts.append("Brief note: " + brief["note"])
    return "\n\n".join(p for p in parts if p)


def worker_settings(tree: Path = TREE) -> str:
    return json.dumps({"sandbox": {"enabled": True, "allowUnsandboxedCommands": False, "autoAllowBashIfSandboxed": False,
                                   "filesystem": {"denyWrite": [str(tree / r) for r in PROTECTED_REL]}}})


def denied_rules(tree: Path = TREE) -> str:
    edit = [f"Edit(/{tree / r}/**)" if not r.endswith((".toml", ".log")) else f"Edit(/{tree / r})" for r in PROTECTED_REL]
    return ",".join([DENIED] + edit + [f"Read(/{tree / 'eval' / 'locked'}/**)"])


def worker_cmd(model: str, extra_dirs: list[Path], tree: Path = TREE) -> list[str]:
    cmd = [CLAUDE_BIN, "-p", "--model", model, "--permission-mode", "acceptEdits", "--setting-sources", "", "--strict-mcp-config",
           "--settings", worker_settings(tree), "--output-format", "json"]
    for d in extra_dirs:
        cmd += ["--add-dir", str(d)]
    cmd += ["--allowedTools", ALLOWED, "--disallowedTools", denied_rules(tree)]
    return cmd


def run_worker(model: str, prompt: str, extra_dirs: list[Path], outdir: Path, cwd: Path | None = None) -> tuple[int, dict]:
    outdir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PATH=WORK_PATH)
    tree = cwd or TREE
    p = subprocess.Popen(worker_cmd(model, extra_dirs, tree), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, cwd=str(tree), env=env, start_new_session=True)
    try:
        so, se = p.communicate(prompt, timeout=WORKER_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(p.pid, 9)
        except ProcessLookupError:
            pass
        p.communicate()
        (outdir / "worker.err").write_text("timeout")
        return 124, {}
    (outdir / "worker.json").write_text(so)
    (outdir / "worker.err").write_text(se[-2000:])
    info = {}
    try:
        for e in json.loads(so):
            if e.get("type") == "result":
                info = {"is_error": e.get("is_error"), "turns": e.get("num_turns"), "cost_usd": e.get("total_cost_usd"),
                        "denials": len(e.get("permission_denials", []))}
    except Exception:
        pass
    return p.returncode, info


def run_checks(brief: dict, runner=None, cwd: Path | None = None) -> list[dict]:
    rows = []
    env = dict(os.environ, PATH=WORK_PATH)
    runner = runner or (lambda cmd: subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=CHECK_TIMEOUT_S,
                                                   cwd=str(cwd or TREE), env=env))
    cmds = []
    for t in brief.get("tests", []):
        cmds.append(f"python3 -m pytest {shlex.quote(t)} -q")
    cmds += brief.get("check", [])
    if not cmds:
        rows.append({"cmd": "(none)", "rc": 1, "tail": "brief has no done-check: refusing to pass it"})
    for c in cmds:
        r = runner(c)
        rows.append({"cmd": c, "rc": r.returncode, "tail": (r.stdout or "")[-200:].strip().splitlines()[-1:] or [""]})
    return rows


def sh(cmd: list[str] | str, timeout=900, shell=False):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, shell=shell)


def live_quiet(min_age_s: int = 600) -> tuple[bool, str]:
    try:
        r = sh(["ssh", "pc", "powershell -NoProfile -Command \"if (Test-Path C:\\cluster\\voice-improve\\state\\live.flag) { [int]((Get-Date)-(Get-Item C:\\cluster\\voice-improve\\state\\live.flag).LastWriteTime).TotalSeconds } else { 999999 }\""], 90)
        age = int(r.stdout.strip().splitlines()[-1])
        return age >= min_age_s, f"live.flag {age} s old"
    except Exception as e:
        return False, f"live.flag unreadable ({type(e).__name__}): treated as live"


def pc_queue_idle() -> tuple[bool, str]:
    try:
        r = sh(["ssh", "pc", "schtasks /query /tn voice-improve-nightly /fo csv /nh"], 90)
    except Exception as e:
        return False, f"nightly task state unreadable ({type(e).__name__})"
    if r.returncode != 0 or not r.stdout.strip():
        return False, f"nightly task state unreadable (rc={r.returncode})"
    if "Running" in r.stdout:
        return False, "voice-improve-nightly is running: no push, no dry run"
    return True, "nightly task not running"


def push() -> tuple[bool, str]:
    r = sh([str(TREE / "ops" / "push.sh"), "--autopilot"], 900)
    return r.returncode == 0, (r.stdout + r.stderr).strip().splitlines()[-1:][0] if (r.stdout + r.stderr).strip() else f"rc={r.returncode}"


def dry_run_verdict(text: str) -> tuple[bool, bool, str]:
    ended = "after-run rc=" in text or re.search(r"\+\d{4} (stopped|another run holds the lock)", text) is not None
    bad = re.findall(r"(?m)^\S+ (FAIL \w+:|stop before \w+|stop \w+:)", text) + re.findall(r"(?m)\+\d{4} (stopped \(.*|rc=\d+, retry.*|another run holds the lock)$", text)
    if not ended:
        return False, False, "dry run log has no end line"
    if bad:
        return True, False, "dry run: " + "; ".join(bad)[:160]
    if "queue finished" not in text:
        return True, False, "dry run: no 'queue finished' line"
    return True, True, "dry run: queue finished"


def pc_dry_run(wait_s: int = 900) -> tuple[bool, str]:
    ps = lambda c: sh(["ssh", "pc", c], 120)
    names = lambda: set(ps("powershell -NoProfile -Command \"Get-ChildItem C:\\cluster\\voice-improve\\logs\\queue-dryrun-*.log | ForEach-Object Name\"").stdout.split())
    try:
        idle, why = pc_queue_idle()
        if not idle:
            return False, why
        before = names()
        ps("powershell -NoProfile -Command \"New-Item -Force C:\\cluster\\voice-improve\\state\\DRYRUN -Value nolive | Out-Null; schtasks /run /tn voice-improve-nightly\"")
        t0 = time.time(); verdict = "no new dry-run log (task did not start?)"
        while time.time() - t0 < wait_s:
            time.sleep(20)
            new = sorted(names() - before)
            if not new:
                continue
            r = ps(f"powershell -NoProfile -Command \"Get-Content -Raw C:\\cluster\\voice-improve\\logs\\{new[-1]}\"")
            ended, ok, verdict = dry_run_verdict(r.stdout.replace("\r", ""))
            if ended:
                return ok, verdict
        return False, verdict
    finally:
        try:
            ps("powershell -NoProfile -Command \"Remove-Item -Force -ErrorAction SilentlyContinue C:\\cluster\\voice-improve\\state\\DRYRUN\"")
        except Exception:
            pass


def deliver(serving: bool, d: dict) -> tuple[bool, str]:
    now = (d.get("now_fn") or dt.datetime.now)()
    ok, why = gate_clock(now)
    if not ok:
        return False, "no push: " + why
    ok, why = (d.get("queue_idle") or pc_queue_idle)()
    if not ok:
        return False, why
    if serving:
        ok, why = (d.get("live_quiet") or live_quiet)()
        if not ok:
            return False, "deploy waits for a quiet 10 min: " + why
    ok, why = (d.get("push") or push)()
    if not ok:
        return False, why
    return (d.get("dry_run") or pc_dry_run)()


def run_slot(now: dt.datetime, dry: bool = False, deps: dict | None = None) -> dict:
    d = deps or {}
    tree = d.get("tree", TREE)
    apd = tree / "autopilot"
    kill = d.get("kill", KILL)
    log = apd / "runs" / f"{now:%Y-%m-%d}" / "autopilot.log"
    out = {"gates": [], "action": "none"}
    _say = (lambda m: print(m)) if dry else (lambda m: say(m, log))

    def gate(name, ok, why):
        out["gates"].append((name, ok, why)); _say(f"gate {name}: {'ok' if ok else 'STOP'} ({why})")
        return ok
    if not gate("kill_switch", not kill.exists(), "AUTOPILOT_OFF present" if kill.exists() else "no kill switch"):
        out["action"] = "stopped: kill switch"; return out
    state = load_state(apd / "state.json")
    today = f"{now:%Y-%m-%d}"
    runs_today = state.get("daily", {}).get(today, 0)
    if not gate("daily_cap", runs_today < MAX_RUNS_PER_DAY, f"{runs_today} of {MAX_RUNS_PER_DAY} worker runs today"):
        out["action"] = "stopped: daily cap"; return out
    ok, why = (d.get("clock") or gate_clock)(now)
    if not gate("clock", ok, why):
        out["action"] = "stopped: code freeze"; return out
    ok, why = (d.get("pc_up") or pc_up)()
    if not gate("pc", ok, why):
        out["action"] = "stopped: PC down"; return out
    tier = (d.get("tier") or budget_tier)()
    if not gate("budget", tier != "RED", f"tier {tier}"):
        out["action"] = "stopped: budget RED"; (d.get("tg") or tg)("voice autopilot: budget RED, no build run today.", dry); return out
    briefs = load_toml(apd / "briefs.toml")["brief"]
    waiting = [k for k, v in state.get("briefs", {}).items() if v.get("needs_push")]
    if not dry and not d.get("no_push") and waiting:
        serving = any(b.get("serving") for b in briefs if b["id"] in waiting)
        okp, wp = deliver(serving, d)
        _say(f"retry earlier push {waiting}: {okp} ({wp})")
        if okp:
            for k in waiting:
                v = state["briefs"][k]; v.pop("needs_push", None)
                if v.get("status") == "awaiting_deploy":
                    v["status"] = "done"
            save_state(state, apd / "state.json")
    br, why = pick(briefs, state)
    _say(f"pick: {br['id'] if br else None} ({why})")
    if not br:
        out["action"] = "nothing to do"; return out
    bs = state.setdefault("briefs", {}).setdefault(br["id"], {"status": "pending", "tries": 0})
    attempt = bs.get("tries", 0) + 1
    model, mwhy = effective_model(br, tier, attempt)
    out.update(brief=br["id"], model=model, attempt=attempt)
    extra = owned_roots(br.get("owns", []))
    add_dirs = [p if p.is_dir() else p.parent for p in extra]
    cmd = worker_cmd(model, add_dirs)
    _say("claude command: " + " ".join(shlex.quote(c) for c in cmd) + " < prompt")
    prompt = build_prompt(br, d.get("md"))
    _say(f"prompt: {len(prompt)} chars, model {mwhy}, attempt {attempt}")
    if dry:
        out["action"] = "dry run: would run the worker"; out["cmd"] = cmd; return out
    snap_dir = d.get("snapshot_dir", apd / "snapshots"); snap = snap_dir / f"{today}-{br['id']}-{attempt}.tgz"
    before = snapshot(tree, extra, snap) if "snapshot" not in d else d["snapshot"](tree, extra, snap)
    state.setdefault("daily", {})[today] = runs_today + 1
    bs["tries"] = attempt; bs["status"] = "running"; save_state(state, apd / "state.json")
    rundir = apd / "runs" / today / f"{br['id']}-{attempt}"
    rc, info = d["worker"](model, prompt, add_dirs, rundir) if d.get("worker") else run_worker(model, prompt, add_dirs, rundir, tree)
    _say(f"worker rc={rc} {info}")
    rows = d["checks"](br) if d.get("checks") else run_checks(br, cwd=tree)
    after = manifest(tree, extra)
    bad = changed_outside_ownership(before, after, br.get("owns", []), tree)
    passed = rc == 0 and all(r["rc"] == 0 for r in rows) and not bad
    for r in rows:
        _say(f"check rc={r['rc']}: {r['cmd']}")
    if bad:
        _say(f"ownership violation: {len(bad)} files outside 'You own': {bad[:5]}")
    (rundir / "checks.json").parent.mkdir(parents=True, exist_ok=True)
    (rundir / "checks.json").write_text(json.dumps({"rc": rc, "info": info, "checks": rows, "violations": bad}, default=str, indent=1))
    if passed:
        bs["status"] = "done"; bs["done_at"] = now.isoformat(timespec="minutes")
        out["action"] = "passed"
        pushed, pwhy = True, "not pushed (no_push)"
        if not d.get("no_push"):
            pushed, pwhy = deliver(bool(br.get("serving")), d)
            if not pushed and pwhy.startswith("deploy waits"):
                bs["status"] = "awaiting_deploy"; out["action"] = "passed, " + pwhy
            bs["needs_push"] = not pushed
        _say(f"push: {pushed} ({pwhy})")
    else:
        restore(snap, before, tree, extra, keep=rundir / "preserved")
        bs["status"] = "pending"; bs["last_fail"] = [r["cmd"] for r in rows if r["rc"] != 0][:5] + (["ownership"] if bad else []) + ([f"worker rc={rc}"] if rc else [])
        if attempt >= 2:
            bs["status"] = "parked"; out["action"] = "parked"
            (d.get("tg") or tg)(f"voice autopilot: brief {br['id']} PARKED after 2 tries. Failing checks: {bs['last_fail']} (counts and ids only). "
                                f"Snapshot restored; post-run copies in autopilot/runs/{today}/{br['id']}-{attempt}/preserved.", False)
        else:
            out["action"] = "failed, restored, retry one tier up next slot"
    save_state(state, apd / "state.json")
    _say(f"result: {out['action']}")
    return out


def gonogo(dry: bool, now: dt.datetime | None = None) -> int:
    now = now or dt.datetime.now()
    m = now.hour * 60 + now.minute
    if not (GONOGO_WINDOW[0] <= m < GONOGO_WINDOW[1]):
        print(f"gonogo: {now:%H:%M} outside 17:20-17:50, skipped"); return 0
    if dry:
        print("gonogo: would run the PC stub dry run; on failure push autopilot/last_good/config.toml"); return 0
    idle, iwhy = pc_queue_idle()
    if not idle:
        say(f"go/no-go: skipped ({iwhy})", AP / "runs" / f"{dt.date.today()}" / "autopilot.log"); return 0
    ok, why = pc_dry_run()
    lg = AP / "last_good"
    if ok:
        lg.mkdir(parents=True, exist_ok=True)
        sh(["scp", "-q", "pc:C:/cluster/voice-improve/config.toml", str(lg / "config.toml")], 120)
        say("go/no-go: GO (" + why + ")", AP / "runs" / f"{dt.date.today()}" / "autopilot.log"); return 0
    msg = "voice autopilot 17:30: dry run FAILED (" + why + "). "
    if (lg / "config.toml").exists():
        r = sh(["scp", "-q", str(lg / "config.toml"), "pc:C:/cluster/voice-improve/config.toml"], 120)
        msg += "Tonight runs yesterday's stage list (last_good config pushed, rc=%d)." % r.returncode
    else:
        msg += "No last_good config yet; tonight runs what is on the PC."
    tg(msg); return 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--slot", action="store_true")
    ap.add_argument("--gonogo", action="store_true"); ap.add_argument("--status", action="store_true")
    ap.add_argument("--now", default=None, help="HH:MM, test only: pretend it is this time today")
    a = ap.parse_args(argv)
    if a.status:
        print(json.dumps(load_state(), indent=1)); return 0
    AP.mkdir(parents=True, exist_ok=True)
    lockf = open(AP / ".lock", "w")
    try:
        fcntl.flock(lockf, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("another picker holds the lock"); return 3
    if a.gonogo:
        if KILL.exists():
            print("kill switch: no go/no-go"); return 0
        return gonogo(a.dry_run)
    now = dt.datetime.now()
    if a.now:
        now = now.replace(hour=int(a.now[:2]), minute=int(a.now[3:5]), second=0, microsecond=0)
    res = run_slot(now, dry=a.dry_run)
    return 0 if res["action"] in ("passed", "nothing to do") or res["action"].startswith(("dry run", "stopped")) else 1


if __name__ == "__main__":
    sys.exit(main())
