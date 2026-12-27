#!/usr/bin/env python3
from __future__ import annotations

import argparse
import copy
import datetime as dt
import glob
import json
import math
import os
import re
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("DAYLAB_ROOT") or (HERE.parents[1] if (HERE.parents[1] / "lab" / "coachlab").exists()
                                             else "/mnt/c/cluster/prompt-coach"))
for _p in (ROOT / "lab", ROOT / "serve"):
    sys.path.insert(0, str(_p))

from coachlab import config as C  # noqa: E402
from coachlab import guard as G  # noqa: E402
from coachlab import week as W  # noqa: E402

WIN_ROOT = r"C:\cluster\prompt-coach"
WSL_C = os.environ.get("DAYLAB_WSL_C", "/mnt/c")
LLAMA = r"C:\cluster\llama.cpp"
MODELS = r"C:\models\prompt-coach"
GGUF4B = MODELS + r"\qwen3.5-4b\gguf"
M_Q4 = GGUF4B + r"\Qwen3.5-4B-Q4_K_M.gguf"
M_Q8 = GGUF4B + r"\Qwen3.5-4B-Q8_0.gguf"
M_F16 = GGUF4B + r"\Qwen3.5-4B-F16.gguf"
M_DRAFT = MODELS + r"\draft\draft.gguf"
PC_SERVE = WIN_ROOT + r"\serve"
LORA_DIR = PC_SERVE + r"\lora"
POWERSHELL = "powershell.exe"
PS = [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass"]
STAGE_ARM_DIR = PC_SERVE

SWAP_A = '[{"id":0,"scale":1.0},{"id":1,"scale":0.0}]'
SWAP_B = '[{"id":0,"scale":0.0},{"id":1,"scale":1.0}]'
ARMS = {
    "base": ("base", "", "", {}),
    "plain": ("base", "", "", {"mode": "plain"}),
    "nocache": ("base", "", "", {"no_cache": True}),
    "nographs": ("base", "", "GGML_CUDA_DISABLE_GRAPHS=1", {}),
    "nofa": ("base", "-fa off", "", {}),
    "ngram-simple": ("base", "--spec-type ngram-simple", "", {}),
    "ngram-mod": ("base", "--spec-type ngram-mod", "", {}),
    "mtp": ("base", "--spec-type draft-mtp", "", {}),
    "draft": ("base", "-md DRAFT", "", {}),
    "lora-1": ("base", "--lora LORA_A", "", {}),
    "lora-swap-a": ("base", "--lora LORA_A --lora LORA_B --lora-init-without-apply", "", {"lora": SWAP_A}),
    "lora-swap-b": ("base", "--lora LORA_A --lora LORA_B --lora-init-without-apply", "", {"lora": SWAP_B}),
    "q8": ("q8", "", "", {}),
    "merged": ("merged", "", "", {}),
    "nofusion": ("base", "", "GGML_CUDA_DISABLE_FUSION=1", {}),
    "ngram-simple-nographs": ("base", "--spec-type ngram-simple", "GGML_CUDA_DISABLE_GRAPHS=1", {}),
}


class Skip(Exception):
    pass


def safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]", "_", name)


def hm_minutes(s: str) -> int:
    h, m = s.strip().split(":")
    return int(h) * 60 + int(m)


def allowed_window(never: str) -> str:
    a, b = [x.strip() for x in never.split("-")]
    return f"{b}-{a}"


def clock_ok(rules: dict, now: dt.datetime) -> tuple[bool, str]:
    if G.in_train_window(rules["never"], now):
        return False, f"inside never window {rules['never']}"
    if now.hour * 60 + now.minute >= hm_minutes(rules["stop_by"]):
        return False, f"after stop_by {rules['stop_by']}"
    return True, ""


def wsl_path(win: str) -> str:
    m = re.match(r"^([A-Za-z]):[\\/](.*)$", win)
    if not m:
        return win
    return f"{WSL_C}/{m.group(2).replace(chr(92), '/')}"


def flag_tokens(flags: str) -> list[str]:
    return [t for t in flags.split() if t.startswith("-")]


def pct(vals: list[float], q: float) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    return s[max(0, math.ceil(q * len(s)) - 1)]


def med(vals: list[float]) -> float | None:
    return round(statistics.median(vals), 2) if vals else None


def summarize(rows: list[dict]) -> dict:
    tot = [r["total_ms"] for r in rows if r.get("total_ms") is not None]
    ttft = [r["ttft_ms"] for r in rows if r.get("ttft_ms") is not None]
    mpt = [r["ms_per_tok"] for r in rows if r.get("ms_per_tok") is not None]
    dn = sum(r.get("draft_n") or 0 for r in rows)
    da = sum(r.get("draft_accepted") or 0 for r in rows)
    p90 = pct(tot, 0.9)
    return {"n": len(rows), "median_total_ms": med(tot), "p90_total_ms": None if p90 is None else round(p90, 2),
            "median_ms_per_tok": None if not mpt else round(statistics.median(mpt), 3), "median_ttft_ms": med(ttft),
            "acceptance": round(da / dn, 3) if dn else None}


class Lab:

    def __init__(self, cfg: dict, sched: dict, day: dt.date, out_dir: Path, *, now_fn=None, guard_fn=None,
                 run_fn=None, popen_fn=None, health_fn=None, post_fn=None, sleep=time.sleep, exists_fn=None,
                 prompts: list[str] | None = None, dry_run: bool = False):
        self.cfg, self.sched, self.day = cfg, sched, day
        self.rules = sched["day_rules"]
        self.entry = W.day_entry(sched, day)
        self.out = out_dir
        self.now = now_fn or (lambda: dt.datetime.now(G.tz()))
        self.guard = guard_fn or self._guard
        self.run = run_fn or (lambda cmd, **kw: subprocess.run(cmd, capture_output=True, text=True, **kw))
        self.popen = popen_fn or subprocess.Popen
        self.health = health_fn or self._health
        self.post = post_fn
        self.sleep = sleep
        self.dry = dry_run
        self.exists = exists_fn or (lambda win: True if dry_run else os.path.exists(wsl_path(win)))
        self.prompts = prompts
        self.url = self.rules["url"]
        self.port = int(self.rules["port"])
        self.log_win = self.rules["log"]
        self.summary = {"date": day.isoformat(), "id": (self.entry or {}).get("id"), "arms": {}, "k2_fused_gdn": None}
        self.help_text: str | None = None

    def log(self, msg: str):
        line = f"{dt.datetime.now().strftime('%F %T')} {msg}"
        print(line, flush=True)
        if not self.dry:
            self.out.mkdir(parents=True, exist_ok=True)
            with open(self.out / "day_lab.log", "a") as f:
                f.write(line + "\n")

    def save(self):
        if self.dry:
            return
        self.out.mkdir(parents=True, exist_ok=True)
        (self.out / "summary.json").write_text(json.dumps(self.summary, indent=2))

    def _guard(self) -> tuple[bool, str]:
        gc = copy.deepcopy(self.cfg)
        gc["period"]["train_window"] = allowed_window(self.rules["never"])
        gc["guard"]["own_mb"] = int(self.rules["own_mb"])
        return G.check(gc, now=self.now())

    def _health(self) -> bool:
        try:
            return b'"ok"' in urllib.request.urlopen(self.url + "/health", timeout=3).read()
        except Exception:
            return False

    def set(self, arm: str, status: str, reason: str = "", **kw):
        self.summary["arms"][arm] = {"status": status, "reason": reason, **kw}
        self.log(f"ARM {arm}: {status} {reason}".rstrip())
        self.save()

    def base_model(self) -> str:
        if self.exists(M_Q4):
            return M_Q4
        p = Path(wsl_path(r"C:\cluster\big-model.txt"))
        if not self.dry and p.exists():
            return p.read_text().splitlines()[0].strip()
        return M_Q4 if self.dry else ""

    def is_4b(self, m: str) -> bool:
        return "qwen3.5" in m.lower()

    def latest_merged(self) -> str | None:
        if self.dry:
            return MODELS + r"\challenger\<period>\merged-Q4_K_M.gguf"
        hits = glob.glob(wsl_path(MODELS + r"\challenger") + "/*/merged-Q4_K_M.gguf")
        if not hits:
            return None
        newest = max(hits, key=os.path.getmtime)
        rel = os.path.relpath(newest, wsl_path(MODELS)).replace("/", "\\")
        return MODELS + "\\" + rel

    def quant_target(self, spec: str) -> tuple[str, str, list[str]]:
        typ, _, out = spec.partition("+out-")
        if spec == "Q4_K_M":
            return M_Q4, typ, []
        if spec == "Q8_0":
            return M_Q8, typ, []
        if out:
            return GGUF4B + f"\\Qwen3.5-4B-{typ}-out{out.replace('_', '')}.gguf", typ, ["--output-tensor-type", out]
        return GGUF4B + f"\\Qwen3.5-4B-{typ}.gguf", typ, []

    def ensure_quant(self, spec: str) -> str:
        target, typ, extra = self.quant_target(spec)
        if self.exists(target):
            return target
        if not self.exists(M_F16):
            raise Skip(f"no F16 GGUF at {M_F16} and no {target}")
        exe = LLAMA + r"\llama-quantize.exe"
        if not self.exists(exe):
            raise Skip(f"llama-quantize.exe missing at {exe}")
        if self.dry:
            return target
        tmp = target + ".tmp"
        self.log(f"quantize {typ} {extra} -> {target} (CPU)")
        r = self.run([exe, *extra, M_F16, tmp, typ], timeout=3600)
        if r.returncode != 0 or not os.path.exists(wsl_path(tmp)):
            raise Skip(f"llama-quantize rc={r.returncode}: {(r.stderr or r.stdout or '')[-200:].strip()}")
        os.replace(wsl_path(tmp), wsl_path(target))
        return target

    def make_loras(self) -> tuple[str, str]:
        a, b = LORA_DIR + r"\qwen35-a.gguf", LORA_DIR + r"\qwen35-b.gguf"
        if not (self.exists(a) and self.exists(b)):
            r = self.run([*PS, "-File", PC_SERVE + r"\make-loras.ps1", "-Arch", "qwen35", "-Cfg", "qwen3.5-4b.config.json"],
                         timeout=600)
            if not (self.exists(a) and self.exists(b)):
                raise Skip(f"dummy LoRA GGUFs missing (make-loras rc={getattr(r, 'returncode', '?')})")
        return a, b

    def resolve(self, name: str) -> dict:
        combo = ("", "Q4_K_M")
        if name == "combo":
            combo = (self.entry.get("combo_flags", "") or "", self.entry.get("combo_model", "Q4_K_M") or "Q4_K_M")
            kind, flags, env, extra = "combo", combo[0], "", {}
        elif name.startswith("quant:"):
            kind, flags, env, extra = "quant", "", "", {}
        elif name in ARMS:
            kind, flags, env, extra = ARMS[name][0], ARMS[name][1], ARMS[name][2], dict(ARMS[name][3])
        else:
            raise Skip(f"unknown arm {name}")
        base = self.base_model()
        if not base:
            raise Skip("no base model on the PC")
        model, note, bench = base, ("qwen3.5-4b Q4_K_M" if base == M_Q4 else "fallback model"), True
        if kind == "q8":
            if not self.is_4b(base):
                raise Skip("no Q8 of the fallback model on the PC")
            model, note = M_Q8, "qwen3.5-4b Q8_0"
            if not self.exists(model):
                raise Skip(f"{model} not on the PC")
        elif kind == "merged":
            model = self.latest_merged()
            if not model:
                raise Skip("no merged-Q4_K_M.gguf under C:\\models\\prompt-coach\\challenger\\*")
            note = "merged challenger Q4_K_M"
        elif kind == "quant":
            spec_t = name.split(":", 1)[1]
            if not self.is_4b(base):
                raise Skip("quant arms need the Qwen3.5-4B base")
            model, note = self.ensure_quant(spec_t), f"qwen3.5-4b {spec_t}"
        elif kind == "combo":
            cm = combo[1]
            if cm and cm != "Q4_K_M":
                if not self.is_4b(base):
                    raise Skip("combo model needs the Qwen3.5-4B base")
                model = self.ensure_quant(cm)
            note = f"combo {cm}"
        if "DRAFT" in flags:
            if not self.exists(M_DRAFT):
                raise Skip(f"no draft gguf at {M_DRAFT}")
            flags = flags.replace("DRAFT", f'"{M_DRAFT}"')
        if "draft-mtp" in flags and not self.is_4b(base):
            raise Skip("model has no MTP head")
        if "LORA_" in flags:
            if not self.is_4b(base):
                raise Skip("dummy LoRAs are made for qwen35 only")
            la, lb = self.make_loras()
            flags = flags.replace("LORA_A", la).replace("LORA_B", lb)
        if not self.exists(model):
            raise Skip(f"model missing: {model}")
        self.check_flags(flags)
        return {"model": model, "flags": flags, "env": env, "extra": extra, "note": note, "bench": kind == "quant",
                "key": (model, flags, env)}

    def check_flags(self, flags: str):
        if self.dry or not flag_tokens(flags):
            return
        if self.help_text is None:
            r = self.run([LLAMA + r"\llama-server.exe", "--help"], timeout=60)
            self.help_text = (r.stdout or "") + (r.stderr or "")
        if not self.help_text.strip():
            return
        for f in flag_tokens(flags):
            if f not in self.help_text:
                raise Skip(f"flag {f} not in this llama-server build")

    @staticmethod
    def arm_file_text(plan: dict) -> str:
        lines = [plan["model"], plan["flags"]]
        if plan["env"]:
            lines.append("ENV " + plan["env"])
        return "\r\n".join(lines) + "\r\n"

    def serve_cmd(self, armfile_win: str) -> list[str]:
        return [*PS, "-File", PC_SERVE + r"\coach-serve.ps1", "-ArmFile", armfile_win, "-Port", str(self.port),
                "-Log", self.log_win]

    def stop_cmd(self) -> list[str]:
        return [*PS, "-File", PC_SERVE + r"\coach-stop.ps1", "-Port", str(self.port)]

    def start_server(self, name: str, plan: dict):
        if self.health():
            return None, f"port {self.port} already answers /health before start; refusing to measure a foreign server"
        win = STAGE_ARM_DIR + f"\\arm-day-{safe(name)}.txt"
        Path(wsl_path(win)).parent.mkdir(parents=True, exist_ok=True)
        Path(wsl_path(win)).write_text(self.arm_file_text(plan))
        self.out.mkdir(parents=True, exist_ok=True)
        proc = self.popen(self.serve_cmd(win), stdout=open(self.out / f"server-{safe(name)}.out", "ab"),
                          stderr=subprocess.STDOUT)
        t = 0
        while t < 180:
            if self.health():
                return proc, None
            if proc.poll() is not None:
                return proc, f"server exited early (rc={proc.poll()}): {self.log_tail()}"
            self.sleep(3)
            t += 3
        return proc, f"server not healthy after 180 s: {self.log_tail()}"

    def log_tail(self) -> str:
        try:
            lines = Path(wsl_path(self.log_win)).read_text(errors="replace").splitlines()
            return " | ".join(x.strip() for x in lines[-4:])[-400:]
        except OSError:
            return "(log unreadable)"

    def stop_server(self, proc):
        try:
            self.run(self.stop_cmd(), timeout=60)
        except Exception as e:
            self.log(f"stop :{self.port} error {e}")
        if proc is not None:
            try:
                proc.terminate()
            except Exception:
                pass
        self.sleep(3)

    def k2_check(self):
        if self.summary["k2_fused_gdn"] is not None:
            return
        pat = re.compile(r"fused.*gated.*delta|gated.*delta.*fused|fused.*delta.?net", re.I)
        try:
            hits = [x.strip() for x in Path(wsl_path(self.log_win)).read_text(errors="replace").splitlines() if pat.search(x)]
        except OSError:
            hits = []
        self.summary["k2_fused_gdn"] = hits[-1][:300] if hits else "no fused Gated DeltaNet line in the server log"
        self.log(f"K2: {self.summary['k2_fused_gdn']}")

    def body(self, text: str, extra: dict) -> dict:
        import latency as L
        stream = extra.get("mode", "stream") == "stream"
        b = {"model": "coach", "temperature": 0, "seed": 7, "max_tokens": 96, "stream": stream,
             "cache_prompt": not extra.get("no_cache", False),
             "messages": [{"role": "system", "content": L.SYSTEM}, {"role": "user", "content": text}],
             "chat_template_kwargs": {"enable_thinking": False}}
        if stream:
            b["stream_options"] = {"include_usage": True}
        if extra.get("lora"):
            b["lora"] = json.loads(extra["lora"])
        return b

    def do_post(self, text: str, extra: dict) -> dict:
        if self.post:
            return self.post(self.url, self.body(text, extra), extra.get("mode", "stream") == "stream", 60)
        import latency as L
        return L.post(self.url, self.body(text, extra), extra.get("mode", "stream") == "stream", 60)

    def load_prompts(self) -> list[str]:
        if self.prompts is not None:
            return self.prompts
        n = int(self.rules.get("requests", 12))
        p = ROOT / "serve" / "results" / "demo" / "rows4b.json"
        try:
            texts = [r["input"] for r in json.loads(p.read_text()) if r.get("input")]
        except Exception as e:
            import latency as L
            self.log(f"prompts: {p} unreadable ({e}); using the 2 built-in latency.py prompts")
            texts = [L.TIMED, L.WARM]
        return texts[:n]

    def measure(self, name: str, plan: dict) -> list[dict]:
        import latency as L
        extra = plan["extra"]
        prompts = self.load_prompts()
        self.do_post(L.WARM, extra)
        rows = []
        for i, text in enumerate(prompts):
            r = self.do_post(text, extra)
            t = r.get("timings") or {}
            dn, da = t.get("draft_n"), t.get("draft_n_accepted")
            row = {"ts": dt.datetime.now().astimezone().isoformat(timespec="seconds"), "date": self.day.isoformat(),
                   "arm": name, "i": i, "note": plan["note"], "ttft_ms": r.get("ttft_ms"), "total_ms": r.get("total_ms"),
                   "prompt_n": t.get("prompt_n"), "predicted_n": t.get("predicted_n"), "predicted_ms": t.get("predicted_ms"),
                   "predicted_per_token_ms": t.get("predicted_per_token_ms"),
                   "ms_per_tok": (t["predicted_ms"] / t["predicted_n"]) if t.get("predicted_n") else t.get("predicted_per_token_ms"),
                   "draft_n": dn, "draft_accepted": da}
            rows.append(row)
            with open(self.out / "latency.jsonl", "a") as f:
                f.write(json.dumps(row) + "\n")
        return rows

    def bench(self, name: str, plan: dict) -> dict | None:
        exe = LLAMA + r"\llama-bench.exe"
        if not self.exists(exe):
            self.log(f"bench {name}: skipped, {exe} missing")
            return None
        reps = int(self.rules.get("bench_reps", 5))
        r = self.run([exe, "-m", plan["model"], "-ngl", "99", "-p", "120", "-n", "50", "-fa", "1", "-r", str(reps),
                      "-o", "jsonl"], timeout=900)
        rows = [json.loads(x) for x in (r.stdout or "").splitlines() if x.startswith("{")]
        if not rows:
            self.log(f"bench {name}: no rows (rc={r.returncode})")
            return None
        out = {}
        with open(self.out / "bench.jsonl", "a") as f:
            for j in rows:
                j["arm"], j["date"] = name, self.day.isoformat()
                f.write(json.dumps(j) + "\n")
                key = "tg_ts" if j.get("n_gen", 0) > 0 else "pp_ts"
                out[key] = j.get("avg_ts")
        return out

    def gate(self) -> tuple[bool, str]:
        ok, why = clock_ok(self.rules, self.now())
        if not ok:
            return False, why
        ok, why = self.guard()
        return (ok, "" if ok else f"guard: {why}")

    def plan_arms(self) -> list[tuple[str, dict | None, str]]:
        out = []
        for name in self.entry["arms"]:
            try:
                out.append((name, self.resolve(name), ""))
            except Skip as e:
                out.append((name, None, str(e)))
        return out

    def run_day(self) -> int:
        arms = list(self.entry["arms"])
        self.log(f"day {self.entry.get('id')} {self.day}: arms {arms}")
        proc, cur_key = None, None
        rc = 0
        for i, name in enumerate(arms):
            ok, why = self.gate()
            if not ok:
                if why.startswith("guard"):
                    rc = 3
                for rest in arms[i:]:
                    self.set(rest, "skip", f"not started: {why}")
                break
            try:
                plan = self.resolve(name)
            except Skip as e:
                self.set(name, "skip", str(e))
                continue
            except Exception as e:
                self.set(name, "fail", f"resolve error: {e!r}")
                continue
            if proc is not None and plan["key"] != cur_key:
                self.stop_server(proc)
                proc = None
            if proc is None:
                self.log(f"ARM {name}: model={plan['model']} flags='{plan['flags']}' env='{plan['env']}'")
                proc, err = self.start_server(name, plan)
                if err:
                    self.set(name, "fail", err)
                    if "refusing to measure" in err:
                        for rest in arms[i + 1:]:
                            self.set(rest, "skip", "not started: " + err)
                        break
                    self.stop_server(proc)
                    proc, cur_key = None, None
                    continue
                cur_key = plan["key"]
                self.k2_check()
            try:
                rows = self.measure(name, plan)
                st = summarize(rows)
                b = self.bench(name, plan) if plan["bench"] else None
                self.set(name, "ok", "", model=plan["model"], flags=plan["flags"], env=plan["env"], **st,
                         **({"bench": b} if b else {}))
            except Exception as e:
                self.set(name, "fail", f"request error: {e!r}"[:300])
        if proc is not None:
            self.stop_server(proc)
        self.save()
        return rc


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    sched = W.load()
    if not sched or "day_rules" not in sched:
        print("no week schedule / day_rules", file=sys.stderr)
        return 2
    tznow = dt.datetime.now(G.tz())
    day = dt.date.fromisoformat(a.date) if a.date else tznow.date()
    entry = W.day_entry(sched, day)
    out = ROOT / "serve" / "results" / "day" / day.isoformat()
    if a.dry_run:
        cfg = {}
    else:
        cfg = C.load()
    lab = Lab(cfg, sched, day, out, dry_run=a.dry_run, now_fn=None)
    if a.dry_run and a.date:
        t14 = dt.datetime.combine(day, dt.time(14, 0), tzinfo=G.tz())
        lab.now = lambda: t14
    if entry is None:
        lab.log(f"{day}: no [[day]] entry; nothing to do")
        return 0
    ok, why = clock_ok(sched["day_rules"], lab.now())
    if not ok:
        lab.log(f"refused: {why}")
        return 0
    if a.dry_run:
        print(f"DRY RUN {day} {entry['id']}: {entry.get('hypothesis', '')}")
        for name, plan, why in lab.plan_arms():
            if plan is None:
                print(f"  {name}: SKIP {why}")
                continue
            print(f"  {name}: server key model={plan['model']}")
            print("     arm file:", repr(lab.arm_file_text(plan)))
            print("     serve   :", " ".join(lab.serve_cmd(STAGE_ARM_DIR + f"\\arm-day-{safe(name)}.txt")))
            print(f"     requests: {lab.rules.get('requests')} + 1 warm-up, extra={plan['extra']}, bench={plan['bench']}")
        return 0
    return lab.run_day()


if __name__ == "__main__":
    sys.exit(main())
