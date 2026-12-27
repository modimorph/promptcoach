#!/usr/bin/env python3
'promote.py: the ONLY code path that swaps a served adapter or voice state (plan 5.5; GOVERNANCE.md section 3,'
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import confirm as CF  # noqa: E402
import verify_eval as VE  # noqa: E402

try:
    import tomllib as _toml
except ModuleNotFoundError:  # pragma: no cover
    import tomli as _toml

MODELS = ("rw", "asr", "tts")
SCHEDULED_ENV = "VI_SCHEDULED_TASK"
PARENT_MARKERS = ("night_run", "queue/run.py", "voice-improve-night")
LEDGER_FIELDS_V1 = ("dataset_sha256", "grader_version", "protocol_sha256", "metric_deltas", "decision", "failing")


class Refused(Exception):
    pass


def parent_command(ppid: int | None = None) -> str:
    try:
        return subprocess.run(["ps", "-o", "command=", "-p", str(ppid or os.getppid())], capture_output=True,
                              text=True, timeout=5).stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def caller_is_scheduled_task(env: dict | None = None, parent_cmd: str | None = None) -> bool:
    env = os.environ if env is None else env
    if env.get(SCHEDULED_ENV) != "1":
        return False
    cmd = parent_command() if parent_cmd is None else parent_cmd
    return any(m in cmd for m in PARENT_MARKERS)


def promote_enabled(config_path: Path | None) -> bool:
    try:
        cfg = _toml.loads(Path(config_path).read_text())
    except Exception:  # noqa: BLE001  missing or unreadable config = off
        return False
    val = cfg.get("promote_enabled", (cfg.get("promote") or {}).get("promote_enabled", False))
    return val is True


def night_dashed(night: str) -> str:
    return f"{night[:4]}-{night[4:6]}-{night[6:8]}" if len(night) == 8 and night.isdigit() else night


def default_hooks() -> dict:
    def _unwired(kind):
        def f(rec):
            raise Refused(f"swap hook for {kind} is not wired yet (GOVERNANCE.md section 3 rule 3)")
        return f
    return {"rw": _unwired("rw"), "asr": _unwired("asr"), "tts": _unwired("tts")}


def promote(night: str, model: str, *, config_path: Path | None = None, state_dir: Path | None = None,
            hooks: dict | None = None, test_mode: bool = False, env: dict | None = None, parent_cmd: str | None = None,
            protocol: dict | None = None, results_fn=None, lock_status_dir: Path | None = None) -> dict:
    state_dir = Path(state_dir or ROOT / "state")
    res = {"promoted": False, "refused": None, "night": night, "model": model}
    try:
        if model not in MODELS:
            raise Refused(f"unknown model {model}")
        if not test_mode and not caller_is_scheduled_task(env, parent_cmd):
            raise Refused("not called by the scheduled task (promotion is not available to an agent step)")
        if not promote_enabled(config_path):
            raise Refused("promote_enabled is not true")
        dn = night_dashed(night)
        status_dir = lock_status_dir or (state_dir / "lock")
        if not VE.promotion_allowed(dn, status_dir):
            raise Refused("verify_eval: promotion not allowed tonight (start/end check missing or failed)")
        s1 = CF.load_decision(state_dir, night, model)
        if s1 is None:
            raise Refused("no decision file")
        if not CF.passes(s1):
            raise Refused("decision does not pass")
        for k in ("dataset_sha256", "protocol_sha256", "protocol_v2_sha256"):
            if not s1.get(k):
                raise Refused(f"decision lacks {k}")
        if not test_mode or protocol is not None:
            if protocol is None:
                from eval import gate as G
                protocol = G.load_protocol_v2()
            if s1["protocol_sha256"] != protocol["_sha256"] or s1["protocol_v2_sha256"] != protocol["_sha256_v2"]:
                raise Refused("decision was made under a different protocol hash")
        ev = CF.evaluate(s1, CF.load_decision(state_dir, night, model, seed2=True), arm=s1.get("arm"),
                         protocol=protocol)
        if ev["verdict"] != "PROMOTE":
            raise Refused(f"confirm: {ev['verdict']} ({ev['reason']})")
        if model == "rw" and not (s1.get("coach_gate_pass") is True and s1.get("coach_adapter") == s1.get("adapter")
                                  and s1.get("adapter")):
            raise Refused("rewriter: coach gate did not pass on the same adapter")
        hooks = hooks or default_hooks()
        if model not in hooks:
            raise Refused(f"no swap hook for {model}")
    except Refused as e:
        res["refused"] = str(e)
        return res

    try:
        swap = hooks[model](s1) or {}
    except Refused as e:
        res["refused"] = str(e)
        return res
    except Exception as e:  # noqa: BLE001
        res.update(refused=None, error=f"swap failed: {type(e).__name__}")
        _entry(res, s1, ev, state_dir, results_fn, verdict="KEEP", issue=res["error"])
        return res
    ledger = {k: s1.get(k) for k in LEDGER_FIELDS_V1}
    ledger.update(metric_deltas=ev["deltas"], decision="promote", failing=[],
                  protocol_v2_sha256=s1["protocol_v2_sha256"], night=night, model=model, arm=s1.get("arm"),
                  verify_eval_digest=_lock_digest(status_dir, dn), t=dt.datetime.now().isoformat(timespec="seconds"),
                  swap=swap if isinstance(swap, dict) else {})
    lp = state_dir / "ledger" / "promote.jsonl"
    lp.parent.mkdir(parents=True, exist_ok=True)
    with open(lp, "a") as f:
        f.write(json.dumps(ledger, sort_keys=True, default=str) + "\n")
    res.update(promoted=True, delta=ev["delta"], ledger=str(lp))
    _entry(res, s1, ev, state_dir, results_fn, verdict="PROMOTE", issue="")
    return res


def _lock_digest(status_dir: Path, dn: str):
    try:
        return json.loads((Path(status_dir) / f"{dn}.json").read_text()).get("end", {}).get("digest")
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def _entry(res: dict, s1: dict, ev: dict, state_dir: Path, results_fn, verdict: str, issue: str) -> None:
    entry = {"date": dt.date.today().isoformat(), "model": res["model"], "arm": s1.get("arm"),
             "data_mix": s1.get("data_mix"), "metrics": ev.get("deltas"), "verdict": verdict, "issues": issue,
             "next_idea": ""}
    if results_fn is None:
        try:
            import results as R  # type: ignore
            results_fn = R.append_entry
        except Exception:  # noqa: BLE001
            def results_fn(e, _p=Path(state_dir) / "results_pending.jsonl"):
                _p.parent.mkdir(parents=True, exist_ok=True)
                with open(_p, "a") as f:
                    f.write(json.dumps(e, sort_keys=True, default=str) + "\n")
    results_fn(entry)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--night", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--config", default=str(ROOT / "config.toml"))
    ap.add_argument("--state", default=str(ROOT / "state"))
    ap.add_argument("--test", action="store_true", help="test mode: temp dirs and stub hooks only")
    a = ap.parse_args(argv)
    hooks = None
    if a.test:
        tmp = os.environ.get("TMPDIR", "/tmp")
        if not str(Path(a.state).resolve()).startswith(str(Path(tmp).resolve())):
            print("refused: --test needs --state under $TMPDIR")
            return 3
        hooks = {m: (lambda rec: {"stub": True}) for m in MODELS}
    r = promote(a.night, a.model, config_path=Path(a.config), state_dir=Path(a.state), hooks=hooks, test_mode=a.test)
    print(json.dumps({k: r.get(k) for k in ("promoted", "refused", "error", "night", "model")}, sort_keys=True))
    if r["promoted"]:
        return 0
    return 4 if r.get("error") else 3


if __name__ == "__main__":
    sys.exit(main())
