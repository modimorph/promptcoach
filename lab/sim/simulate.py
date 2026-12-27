from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import hashlib
import json
import os
import random
import shutil
import sys
import types
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB))
sys.path.insert(0, str(LAB / "tests"))

TZ = dt.timezone(dt.timedelta(hours=3))
FIRST_NIGHT = dt.date(2026, 11, 13)
PLAN = {
    1: {"quality": "good"},
    2: {"quality": "good", "labels": True, "crash": True},
    3: {"block": True},
    4: {"quality": "better"},
    5: {"quality": "worse"},
    6: {"quality": "better"},
    7: {"quality": "good"},
}


class Clock:
    def __init__(self, t):
        self.t = t

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += dt.timedelta(seconds=s)

    def time(self):
        return self.t.timestamp()


def write_overlay(out: Path, night_start: dt.datetime) -> Path:
    p = out / "sim.toml"
    sd = out / "state"
    p.write_text(f'''[period]
anchor = "{night_start.replace(hour=20, minute=0).isoformat()}"
[paths]
data_dir = "{out / 'data'}"
state_dir = "{sd}"
events_dir = "{out / 'events'}"
[guard]
reservations_dir = "{out / 'reservations'}"
poll_s = 600
[train]
base_model = "stub-base"
[gate]
bootstrap = 300
[grammar]
backend = "none"
''')
    return p


def synth_events(day: dt.date, n: int, champ_id: str, approve_p: float, rng: random.Random) -> list[dict]:
    topics = ["build", "test", "deploy", "log", "config", "cache", "branch", "script", "report", "queue"]
    out = []
    for i in range(n):
        t = dt.datetime.combine(day, dt.time(8, 0), TZ) + dt.timedelta(minutes=int(i * 600 / n))
        orig = f"pls fix bad {rng.choice(topics)} number {rng.randint(1, 999)} soon"
        rw = orig.replace("pls fix bad", "Please fix the") + "."
        u = rng.random()
        if u < approve_p:
            dec, final = "approve", rw
        elif u < approve_p + 0.12:
            dec, final = "edit", rw + " Thanks."
        elif u < approve_p + 0.20:
            dec, final = "timeout", orig
        else:
            dec, final = "deny", orig
        lat = int(rng.gauss(420 if champ_id == "base" else 380, 40))
        out.append({"id": f"ev-{day:%m%d}-{i:04d}", "ts": t.isoformat(), "source": "typed", "app": "terminal", "original": orig,
                    "rewrite": rw, "decision": dec, "final_text": final, "latency_ms": max(50, lat), "model_version": champ_id,
                    "schema_version": 1})
    return out


def install_fakes(sim: dict, clock: Clock, log):
    import coachlab.evalrun as EV
    import coachlab.pc_stages as PS
    import coachlab.scorers as SC
    import coachlab.teacher as TE
    import coachlab.train as TR
    from test_gate_ledger import Stub

    def ask_factory(url, model):
        def ask(system, user):
            h = int(hashlib.sha1(user.encode()).hexdigest(), 16)
            if h % 5 == 0:
                return json.dumps({"rewrite": user, "changed": False})
            return json.dumps({"rewrite": user.replace("pls fix bad", "Please fix the") + ".", "changed": True})
        return ask
    TE.http_ask = ask_factory
    PS.Writer = lambda ctx: contextlib.nullcontext()
    ft = types.SimpleNamespace(time=clock.time, sleep=clock.sleep)
    PS.time, TE.time = ft, ft

    def fake_train(arm, data_dir, out, cfg_, deadline, addresses=None, period="", init_adapter=None, **kw):
        rows = sum(1 for _ in open(Path(data_dir) / f"{arm}.jsonl"))
        out.mkdir(parents=True, exist_ok=True)
        ck = out / "ckpt.json"
        total = 10
        start = json.loads(ck.read_text())["step"] if ck.exists() else 0
        if sim.get("crash_once"):
            sim["crash_once"] = False
            ck.write_text(json.dumps({"step": 6}))
            raise RuntimeError("CUDA error: process killed at step 6 (simulated)")
        sim.setdefault("train_log", []).append({"period": period, "arm": arm, "resumed_from": start, "rows": rows, "init": bool(init_adapter)})
        ck.unlink(missing_ok=True)
        q = sim["quality"]
        return {"id": f"lora-{period}-{arm}-{q[:6]:0<6}", "adapter": str(out), "rows": rows, "steps_done": total - start,
                "train_loss": 1.0, "stopped_by_deadline": False}
    TR.train = fake_train

    def fake_eval(base, champ, chall, golden, heldout, out, **kw):
        q = sim["quality"]
        res = {"golden": [], "heldout": []}
        for g in golden:
            champ_out = g["input"] if champ is None else g["ref"]
            chall_out = {"good": g["ref"], "better": g["ref"], "same": g["ref"], "worse": g["input"] + " bad"}[q]
            res["golden"].append({**g, "champ_out": champ_out, "chall_out": chall_out})
        rng = random.Random(f"{sim['period']}-eval")
        delta = {"better": 1.2, "good": 0.0, "same": 0.0, "worse": -1.2}[q]
        for h in heldout:
            base_s = rng.gauss(0, 1)
            res["heldout"].append({"id": h["id"], "label": h["label"], "champ_score": base_s,
                                   "chall_score": base_s + delta * (h["label"] - 0.5) + rng.gauss(0, 0.3 if delta else 0.0)})
        Path(out).write_text(json.dumps(res))
        return {"golden": len(res["golden"]), "heldout": len(res["heldout"])}
    EV.run = fake_eval
    stub = Stub()

    def sim_judge(inp, a, b):
        sc = lambda t: (1 if t.rstrip().endswith(".") else 0) - 2 * (" bad" in t[-5:])
        return "A" if sc(a) > sc(b) else "B" if sc(b) > sc(a) else "tie"
    stub.judge = sim_judge
    SC.RealScorers = lambda *a, **k: stub
    SC.judge_panel = lambda c: {"writer": {"family": "qwen", "fn": stub.judge}}


def owner_labels(data_dir: Path, period: str, prefer: str = "y") -> dict:
    from coachlab import labels as LB
    from coachlab.harvest import read_jsonl
    sheet = data_dir / "labels" / period
    key = {r["item"]: r["a"] for r in read_jsonl(sheet / "key.jsonl")}
    exp = sheet.parent / f"{period}-labels.json"
    exp.write_text(json.dumps({"sheet": period, "labels": {i: ("A" if a == prefer else "B") for i, a in key.items()}}))
    return LB.import_export(exp, sheet)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(LAB / "sim-out"))
    ap.add_argument("--nights", type=int, default=7)
    ap.add_argument("--no-reset", action="store_true")
    a = ap.parse_args(argv)
    out = Path(a.out).resolve()
    if out.exists() and not a.no_reset:
        shutil.rmtree(out)
    out.mkdir(parents=True)
    logf = open(out / "simulation.log", "w")

    def log(msg):
        print(msg)
        logf.write(msg + "\n")
        logf.flush()

    overlay = write_overlay(out, dt.datetime.combine(FIRST_NIGHT, dt.time(20, 0), TZ))
    os.environ["COACH_OVERLAY"] = str(overlay)
    os.environ["COACH_ADAPTER_DIR"] = str(out / "adapters")
    from coachlab import clean as CL
    from coachlab import config as C
    from coachlab import guard as G
    from coachlab import harvest as HV
    from coachlab import nightly as N
    from coachlab import pc_stages as PS
    from coachlab.ledger import Ledger

    clock = Clock(dt.datetime.combine(FIRST_NIGHT, dt.time(19, 30), TZ))
    sim: dict = {}
    install_fakes(sim, clock, log)
    cfg = C.load()
    cfg["harvest"]["max_ts"] = ""
    ledger = Ledger(C.P(cfg["paths"]["state_dir"]))
    rng = random.Random(11)
    ev_dir = C.P(cfg["paths"]["events_dir"])
    ev_dir.mkdir(parents=True, exist_ok=True)
    res_dir = C.P(cfg["guard"]["reservations_dir"])
    res_dir.mkdir(parents=True, exist_ok=True)
    gg = G.load_gpuguard(cfg["guard"]["gpuguard"])
    idle = lambda: (600, 2, 0, False)
    log(f"SIMULATION {a.nights} nights from {FIRST_NIGHT}; no model; root {out}")

    for night in range(1, a.nights + 1):
        day = FIRST_NIGHT + dt.timedelta(days=night - 1)
        sc = PLAN[night]
        clock.t = dt.datetime.combine(day, dt.time(19, 30), TZ)
        log(f"\n===== NIGHT {night} ({day}) scenario: {sc} =====")
        champ_id = ledger.champion()["id"]
        for d_ in ([day - dt.timedelta(days=k) for k in range(4, 0, -1)] if night == 1 else []) + [day]:
            p = 0.55 if champ_id == "base" else 0.68
            with open(ev_dir / f"events-{d_}.jsonl", "w") as f:
                for e in synth_events(d_, 60, champ_id, p, rng):
                    f.write(json.dumps(e) + "\n")
        cfg_h = C.load()
        os.environ["COACH_SIM_MAX_TS"] = clock.t.isoformat()
        ov = out / "sim_night.toml"
        ov.write_text(f'[harvest]\nmax_ts = "{clock.t.astimezone(dt.timezone.utc).isoformat().replace("+00:00", "Z")}"\n')
        os.environ["COACH_OVERLAY"] = f"{overlay}:{ov}"
        rc1 = HV.main([])
        rc2 = CL.main([])
        log(f"mac: harvest rc={rc1}, clean rc={rc2}")
        os.environ["COACH_OVERLAY"] = str(overlay)
        cfg = C.load()
        for f in res_dir.glob("*.json"):
            f.unlink()
        if sc.get("block"):
            (res_dir / "oldproj.json").write_text(json.dumps({"owner": "oldproj", "windows": "00:00-23:59 Turkey time only (sim)", "until": day.isoformat()}))
        if sc.get("labels"):
            prev = f"p{night - 2:05d}-{(FIRST_NIGHT + dt.timedelta(days=night - 2)).strftime('%Y%m%d')}2000"
            got = owner_labels(C.P(cfg["paths"]["data_dir"]), prev)
            log(f"owner labelled sheet {prev}: {got}")
        sim["quality"] = sc.get("quality", "good")
        sim["crash_once"] = bool(sc.get("crash"))
        clock.t = dt.datetime.combine(day, dt.time(20, 5), TZ)
        period = N.run_period(cfg, clock.now())
        sim["period"] = period
        gw = lambda c: G.wait_clear(c.cfg, c.deadline, log=c.log, now_fn=clock.now, sleep=clock.sleep, sampler=idle, gg=gg)
        state = None
        for attempt in (1, 2, 3):
            log(f"-- pc_nightly attempt {attempt} at {clock.now().strftime('%H:%M')}")
            try:
                state = N.run(cfg, PS.STAGES, now=clock.now(), period=period, now_fn=clock.now, log=lambda s: log("   " + s), guard_wait=gw)
                break
            except N.Locked as e:
                log(f"   locked: {e}")
                break
            except Exception as e:
                log(f"   attempt {attempt} FAILED: {type(e).__name__}: {e}")
                N.record_failure(cfg, period, e, 3)
                clock.sleep(60)
        d = (state or {}).get("done", {})
        log(f"RESULT night {night}: finished={bool((state or {}).get('finished'))} stopped={(state or {}).get('stopped')} "
            f"arm={d.get('choose_arm', {}).get('arm')} decision={d.get('decide', {}).get('decision')} "
            f"regate={[(r['period'][:6], r['decision']) for r in d.get('regate', {}).get('regated', [])]} "
            f"champion={ledger.champion()['id']} open_reminders={len(ledger.open_reminders())} attempts={(state or {}).get('attempts')}")
        if sim.get("train_log"):
            log(f"trainer log: {sim['train_log'][-1]}")

    entries = ledger.entries()
    dec = [e for e in entries if e.get("type") == "decision"]
    kinds = {e["decision"] for e in dec}
    resumed = [t for t in sim.get("train_log", []) if t["resumed_from"] > 0]
    blocked = [r for r in (out / "state" / "runs").glob("*/state.json") if "guard" in json.loads(r.read_text()).get("stopped", "")]
    checks = {"promotion": "promote" in kinds, "rejection": "reject" in kinds, "crash+resume": bool(resumed), "gpuguard block": bool(blocked),
              "7 reports": len(list((out / "state" / "reports").glob("*.md"))) == a.nights}
    log("\nCHECKS " + json.dumps(checks))
    from coachlab import dashboard as DB
    html = DB.generate(cfg, out=out / "dashboard.html", last=a.nights, label="SIMULATION (stub models, synthetic popup events, real harvested prompts)")
    log(f"dashboard: {html}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
