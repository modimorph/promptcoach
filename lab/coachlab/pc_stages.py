from __future__ import annotations

import json
import os
import shlex
import subprocess
import time
import urllib.request
from pathlib import Path

from . import config as C
from . import datasets as D
from . import gate as GT
from . import report as RP
from . import teacher as TE
from .deadline import DeadlineExceeded, make_check
from .harvest import read_jsonl
from .nightly import Stage

SCHTASKS = "/mnt/c/Windows/System32/schtasks.exe"
POWERSHELL = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"


def data_dir(ctx) -> Path:
    return C.P(ctx.cfg["paths"]["data_dir"])


def adapters_dir(ctx) -> Path:
    return C.P(os.environ.get("COACH_ADAPTER_DIR", str(C.P(ctx.cfg["paths"]["state_dir"]) / "adapters")))


def writer_up(url: str) -> bool:
    try:
        urllib.request.urlopen(url.rstrip("/").removesuffix("/v1") + "/health", timeout=15)
        return True
    except Exception:
        return False


class Writer:
    def __init__(self, ctx):
        self.ctx, self.url, self.started = ctx, ctx.cfg["teacher"]["base_url"], False

    def __enter__(self):
        if writer_up(self.url):
            self.ctx.log("writer already up: using it, will not stop it")
            return self
        subprocess.run([SCHTASKS, "/run", "/tn", "cluster-writer"], capture_output=True, timeout=60)
        self.started = True
        for _ in range(120):
            time.sleep(5)
            if writer_up(self.url):
                self.ctx.log("writer started")
                return self
        raise RuntimeError("writer did not start in 10 min")

    def __exit__(self, *a):
        if self.started:
            subprocess.run([POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", r"C:\cluster\stop-writer.ps1"], capture_output=True, timeout=120)
            self.ctx.log("writer stopped (we started it)")


def inputs(ctx):
    d = data_dir(ctx)
    p = d / "clean" / "prompts.jsonl"
    if not p.exists():
        raise FileNotFoundError(f"no cleaned prompts at {p}: did the Mac push run?")
    age_h = (time.time() - p.stat().st_mtime) / 3600
    return {"prompts": len(read_jsonl(p)), "events": len(read_jsonl(d / "clean" / "events.jsonl")), "clean_age_h": round(age_h, 1)}


def recal(ctx):
    from . import recal as RC
    r = RC.run(ctx.cfg)
    return {k: r[k] for k in ("ready", "n_labelled", "emb_min", "n_approve", "n_deny") if k in r}


def teacher(ctx):
    d = data_dir(ctx)
    t = ctx.cfg["teacher"]
    cache = d / "teacher" / "cache.jsonl"
    done = {r["pid"] for r in read_jsonl(cache) if r.get("teacher_version") == TE.cache_version(t["version"])}
    frac = ctx.cfg["split"]["dev_fraction"]
    todo = sorted((p for p in read_jsonl(d / "clean" / "prompts.jsonl") if p["pid"] not in done), key=lambda p: not D.is_dev(p["pid"], frac))
    if not todo:
        return {"asked": 0, "note": "nothing new"}
    limit = time.time() + 60 * int(t.get("max_minutes", 60))
    with Writer(ctx):
        st = TE.run(todo, cache, TE.http_ask(t["base_url"], t["model"]), t["version"], t["max_per_period"], t["max_edit_ratio"],
                    deadline=min(limit, time.time() + (ctx.train_deadline - ctx.now()).total_seconds() - 1800))
    return st


def datasets(ctx):
    n = D.build(ctx.cfg, ctx.period, now=ctx.now())
    g = data_dir(ctx) / "golden" / "golden.jsonl"
    if not g.exists():
        prompts = read_jsonl(data_dir(ctx) / "clean" / "prompts.jsonl")
        tv = TE.cache_version(ctx.cfg["teacher"]["version"])
        tch = {r["pid"]: r for r in read_jsonl(data_dir(ctx) / "teacher" / "cache.jsonl") if r.get("teacher_version") == tv}
        dev = [p for p in prompts if D.is_dev(p["pid"], ctx.cfg["split"]["dev_fraction"])]
        rows = D.propose_golden(dev, tch)
        if len(rows) >= ctx.cfg["gate"]["min_golden"]:
            n["golden_frozen"] = D.freeze_golden(rows, g)
        else:
            n["golden_frozen"] = f"not yet: {len(rows)} < {ctx.cfg['gate']['min_golden']} items"
    return n


def choose_arm_logic(cfg: dict, counts: dict, champion: dict, period_index: int) -> str | None:
    rot = cfg["train"]["arm_rotation"]
    mins = cfg["train"]["min_rows"]
    if champion.get("id") == "base":
        return "sft" if counts.get("sft", 0) >= mins["sft"] else None
    for k in range(len(rot)):
        arm = rot[(period_index + k) % len(rot)]
        if counts.get(arm, 0) >= mins[arm]:
            return arm
    return None


def choose_arm(ctx):
    counts = ctx.state["done"]["datasets"]
    if not ctx.cfg["train"].get("base_model"):
        return {"stop_period": True, "why": "train.base_model not set (HF safetensors base not on the PC yet)"}
    if not (data_dir(ctx) / "golden" / "golden.lock").exists():
        return {"stop_period": True, "why": "golden set not frozen yet (teacher needs more dev prompts)"}
    idx = int(ctx.period[1:6]) if ctx.period[1:6].isdigit() else 0
    champ = ctx.ledger.champion()
    if champ.get("adapter") and champ.get("base_model") and champ["base_model"] != ctx.cfg["train"]["base_model"]:
        return {"stop_period": True, "why": f"champion adapter is for base {champ['base_model']}, config base is "
                f"{ctx.cfg['train']['base_model']}: roll back to base or restore the base (the user's decision)"}
    addresses = [e["id"] for e in ctx.ledger.open_reminders()]
    wk = week_pick(ctx, counts, champ)
    if wk is not None:
        if wk["arm"] is None:
            note = "week schedule: no arm meets its minimum (" + "; ".join(wk["skipped"]) + ")"
            ctx.ledger.append({"type": "decision", "id": f"{ctx.period}-none", "period": ctx.period, "arm": None, "decision": "skipped",
                               "failing": [], "gates": {}, "addresses": [], "note": note, "week": wk})
            return {"stop_period": True, "why": note}
        ctx.log(f"week schedule {wk['night_id']}: arm {wk['arm']} (scheduled {wk['scheduled']}, init {wk['init']}"
                + (f", skipped: {'; '.join(wk['skipped'])}" if wk["skipped"] else "") + ")")
        return {"arm": wk["arm"], "addresses": addresses, "init_adapter": wk["init_adapter"], "week": wk}
    arm = choose_arm_logic(ctx.cfg, counts, champ, idx)
    if arm is None:
        ctx.ledger.append({"type": "decision", "id": f"{ctx.period}-none", "period": ctx.period, "arm": None, "decision": "skipped",
                           "failing": [], "gates": {}, "addresses": [], "note": "no arm has enough rows"})
        return {"stop_period": True, "why": "no arm has enough rows"}
    init = champ.get("adapter") if arm in ("kto", "dpo") else None
    return {"arm": arm, "addresses": addresses, "init_adapter": init}


def latest_sft_adapter(ctx) -> str | None:
    for e in reversed(ctx.ledger.entries() if hasattr(ctx.ledger, "entries") else []):
        if e.get("type") == "decision" and e.get("arm") == "sft" and e.get("period") != ctx.period:
            d = adapters_dir(ctx) / e["period"] / "sft" / "adapter"
            if d.exists():
                return str(d)
    return None


def week_pick(ctx, counts: dict, champ: dict) -> dict | None:
    from . import week as W
    sched = W.load()
    n = W.night(sched, W.period_date(ctx.period))
    if n is None:
        return None
    cls = W.class_counts(data_dir(ctx) / "datasets" / ctx.period)
    wk = W.pick(n, counts, cls, sched["min"])
    init = None
    if wk["init"] == "champion":
        init = champ.get("adapter")
    elif wk["init"] == "champion_or_sft":
        init = champ.get("adapter") or latest_sft_adapter(ctx)
    wk["init_adapter"] = init
    return wk


def train(ctx):
    from . import train as TR
    ch = ctx.state["done"]["choose_arm"]
    out = adapters_dir(ctx) / ctx.period / ch["arm"]
    cfg = ctx.cfg
    if ch.get("week", {}).get("train"):
        from . import week as W
        cfg = {**ctx.cfg, "train": W.apply_train(ctx.cfg["train"], ch["arm"], ch["week"]["train"])}
    meta = TR.train(ch["arm"], data_dir(ctx) / "datasets" / ctx.period, out, cfg, ctx.train_deadline.timestamp(),
                    addresses=ch["addresses"], period=ctx.period, init_adapter=ch.get("init_adapter"))
    return {k: meta[k] for k in ("id", "adapter", "rows", "steps_done", "train_loss", "stopped_by_deadline")}


def deadline_stop(ctx, stage: str, err: Exception) -> dict:
    ctx.log(f"DEADLINE in {stage}: {err}; period ends, challenger rejected")
    if not ctx.ledger.decided(ctx.period):
        ctx.ledger.append({"type": "decision", "id": f"{ctx.period}-timeout", "period": ctx.period, "arm": ctx.state.get("done", {}).get("choose_arm", {}).get("arm"),
                           "decision": "error", "failing": [stage], "gates": {}, "addresses": [],
                           "note": f"{stage} hit the window deadline: {err}"[:300]})
    return {"stop_period": True, "why": f"{stage} hit the window deadline", "decision": "reject"}


def eval_gen(ctx):
    from . import evalrun as EV
    golden = D.load_golden(data_dir(ctx) / "golden" / "golden.jsonl")
    held = read_jsonl(data_dir(ctx) / "datasets" / ctx.period / "heldout.jsonl")
    champ = ctx.ledger.champion()
    try:
        return EV.run(ctx.cfg["train"]["base_model"], champ.get("adapter"), ctx.state["done"]["train"]["adapter"], golden, held,
                      ctx.run_dir / "eval_outputs.json", check=make_check(ctx))
    except DeadlineExceeded as e:
        return deadline_stop(ctx, "eval_gen", e)


def labels_dir(ctx) -> Path:
    return data_dir(ctx) / "labels"


def replay_mode(ctx) -> bool:
    return os.environ.get("COACH_JUDGE_REPLAY") == "1" and (ctx.run_dir / "scorer_log.json").exists()


def judge(ctx):
    try:
        return _judge(ctx)
    except DeadlineExceeded as e:
        return deadline_stop(ctx, "judge", e)


def _judge(ctx):
    from . import grammar as GRM
    from . import labels as LB
    from . import scorers as SC
    ev = json.loads((ctx.run_dir / "eval_outputs.json").read_text())
    rows = LB.load_all(labels_dir(ctx))
    if replay_mode(ctx):
        sl = json.loads((ctx.run_dir / "scorer_log.json").read_text())
        rp = SC.Replay(sl["log"], sl["panel"])
        calib = LB.calibrate([r for r in rows if rp.can_judge(r["input"], r["x"], r["y"])], rp.panel) if rows else {}
        r = GT.evaluate(ev["golden"], ev["heldout"], rp, ctx.cfg["gate"], arm=ctx.state["done"]["choose_arm"]["arm"],
                        judges=rp.panel, calib=calib, human=LB.period_votes(labels_dir(ctx), ctx.period))
    else:
        s = ctx.cfg.get("scorers", {})
        base = SC.RealScorers(s.get("emb_model", "sentence-transformers/all-MiniLM-L6-v2"), s.get("nli_model", "cross-encoder/nli-deberta-v3-base"),
                              ctx.cfg["teacher"]["base_url"], ctx.cfg["teacher"]["model"])
        rec = SC.Recorder(base, SC.judge_panel(ctx.cfg), GRM.make(ctx.cfg), check=make_check(ctx))
        with Writer(ctx):
            calib = LB.calibrate(rows, rec.panel) if rows else {}
            r = GT.evaluate(ev["golden"], ev["heldout"], rec, ctx.cfg["gate"], arm=ctx.state["done"]["choose_arm"]["arm"],
                            judges=rec.panel, calib=calib, human=LB.period_votes(labels_dir(ctx), ctx.period))
        (ctx.run_dir / "scorer_log.json").write_text(json.dumps({"log": rec.log, "panel": {n: {"family": j["family"]} for n, j in rec.panel.items()}}))
    (ctx.run_dir / "calibration.json").write_text(json.dumps(calib, indent=1))
    (ctx.run_dir / "gate.json").write_text(json.dumps({"decision": r.decision, "failing": r.failing, "gates": r.gates}, indent=1))
    q = {k: v for k, v in r.gates["quality"].items() if k != "judges"}
    out = {"decision": r.decision, "failing": r.failing, "quality": q}
    sheet_dir = labels_dir(ctx) / ctx.period
    if r.failing == ["quality"] and not (sheet_dir / "items.jsonl").exists():
        pairs = LB.period_pairs(ev["golden"], int(ctx.cfg["gate"].get("sheet_items", 30)), int(ctx.cfg["gate"].get("seed", 7)))
        if pairs:
            out["sheet"] = str(LB.build_sheet(pairs, sheet_dir, ctx.period))
    return out


def run_hook(ctx, adapter: str, cid: str, ledger_id: str) -> dict:
    hook = ctx.cfg.get("serve", {}).get("promote_hook", "")
    if not hook:
        return {"hook": "none configured: serving unchanged until serve/ adds one"}
    cmd = hook.format(adapter=shlex.quote(adapter), id=shlex.quote(cid), base=shlex.quote(ctx.cfg["train"]["base_model"]))
    r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=1800)
    if r.returncode:
        ctx.ledger.append({"type": "hook_error", "id": ledger_id, "rc": r.returncode, "stderr": r.stderr[-400:]})
    return {"hook_rc": r.returncode}


def finish_promote(ctx, e: dict, chall: dict) -> dict:
    L = ctx.ledger
    es = L.entries()
    if any(x.get("type") == "hook" and x.get("id") == e["id"] and x.get("rc") for x in es):
        return {"hook": "failed earlier, rolled back"}
    if L.champion().get("id") != chall["id"]:
        L.set_champion(chall)
    if e.get("addresses") and not any(x.get("type") == "close" and e["id"] in x.get("why", "") for x in es):
        L.close(e["addresses"], f"addressed by promoted {e['id']}")
    if any(x.get("type") == "hook" and x.get("id") == e["id"] for x in es):
        return {"hook": "already run"}
    res = run_hook(ctx, chall["adapter"], chall["id"], e["id"])
    rc = int(res.get("hook_rc", 0))
    L.append({"type": "hook", "id": e["id"], "rc": rc})
    if rc:
        prev = L.rollback()
        if e.get("addresses"):
            L.reopen(e["addresses"], f"promotion {e['id']} rolled back (hook rc={rc})")
        L.append({"type": "decision", "id": f"{e['id']}-hook", "period": e["period"], "arm": e.get("arm"), "decision": "error",
                  "failing": ["promote_hook"], "gates": {}, "addresses": [],
                  "note": f"promote hook rc={rc}; champion rolled back to {prev['id']} (serving unchanged)"})
        res["rolled_back_to"] = prev["id"]
    return res


def decide(ctx):
    tr = ctx.state["done"]["train"]
    ch = ctx.state["done"]["choose_arm"]
    chall = {"id": tr["id"], "adapter": tr["adapter"], "base_model": ctx.cfg["train"]["base_model"], "period": ctx.period, "arm": ch["arm"]}
    prev = ctx.ledger.decided(ctx.period)
    if prev:
        if prev["decision"] == "promote" and prev.get("challenger") == chall["id"]:
            return {"decision": "promote", "ledger_id": prev["id"], "note": "resumed", **finish_promote(ctx, prev, chall)}
        return {"decision": prev["decision"], "note": "already recorded"}
    g = json.loads((ctx.run_dir / "gate.json").read_text())
    e = ctx.ledger.record(ctx.period, ch["arm"], chall, g["decision"], g["gates"], g["failing"], addresses=ch["addresses"])
    out = {"decision": g["decision"], "ledger_id": e["id"]}
    if g["decision"] == "promote":
        out.update(finish_promote(ctx, e, chall))
    return out


def regate(ctx):
    from . import labels as LB
    from . import scorers as SC
    done = []
    champ = ctx.ledger.champion()["id"]
    for e in ctx.ledger.open_reminders():
        p = e["period"]
        rd = C.P(ctx.cfg["paths"]["state_dir"]) / "runs" / p
        votes = LB.period_votes(labels_dir(ctx), p)
        if e["decision"] != "reject" or e["failing"] != ["quality"] or e.get("champion") != champ or not votes:
            continue
        if not (rd / "scorer_log.json").exists():
            continue
        sl = json.loads((rd / "scorer_log.json").read_text())
        ev = json.loads((rd / "eval_outputs.json").read_text())
        rp = SC.Replay(sl["log"], sl["panel"])
        calib = LB.calibrate([r for r in LB.load_all(labels_dir(ctx)) if rp.can_judge(r["input"], r["x"], r["y"])], rp.panel)
        r = GT.evaluate(ev["golden"], ev["heldout"], rp, ctx.cfg["gate"], arm=e["arm"], judges=rp.panel, calib=calib, human=votes)
        (rd / "gate-regate.json").write_text(json.dumps({"decision": r.decision, "failing": r.failing, "gates": r.gates}, indent=1))
        item = {"period": p, "decision": r.decision, "failing": r.failing, "labels": len(votes)}
        if r.decision == "promote":
            tr = json.loads((rd / "state.json").read_text())["done"]["train"]
            chall = {"id": tr["id"], "adapter": tr["adapter"], "base_model": ctx.cfg["train"]["base_model"], "period": p, "arm": e["arm"]}
            ne = ctx.ledger.record(f"{p}-regate", e["arm"], chall, "promote", r.gates, [], addresses=[e["id"]],
                                   note="re-gated with the user's A/B labels")
            item.update(finish_promote(ctx, ne, chall))
            champ = ctx.ledger.champion()["id"]
        done.append(item)
    return {"regated": done}


def report(ctx):
    p = RP.write(ctx.cfg, ctx.period, ctx.state, ctx.ledger)
    return {"report": str(p)}


STAGES = [Stage("inputs", inputs), Stage("recal", recal), Stage("regate", regate), Stage("teacher", teacher, gpu=True), Stage("datasets", datasets), Stage("choose_arm", choose_arm),
          Stage("train", train, gpu=True), Stage("eval_gen", eval_gen, gpu=True), Stage("judge", judge, gpu=True),
          Stage("decide", decide), Stage("report", report, always=True)]
