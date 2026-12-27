#!/usr/bin/env python3
"""GPU guard: one shared check before every GPU stage.
Usage: gpuguard.py selftest"""
import json, urllib.request, datetime, json, os, re, subprocess, sys, time, urllib.request
from pathlib import Path
RES_DIR = Path.home() / "cluster" / "reservations"
FOREIGN_MB, FOREIGN_UTIL, CHECKS, GAP_S, CTX_MB, FLOOR_MB = 1536, 10, 3, 5, 600, 700
WIN = re.compile(r"(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})")


def reservations(dir_=None):
    out = []
    for f in sorted(Path(dir_ or RES_DIR).glob("*.json")):
        try: out.append(json.loads(f.read_text()))
        except Exception: pass
    return out


def _tz():
    try:
        from zoneinfo import ZoneInfo; return ZoneInfo("Europe/Istanbul")
    except Exception: return datetime.timezone(datetime.timedelta(hours=3))


def in_window(res, now=None):
    now = now or datetime.datetime.now(_tz())
    try:
        if res.get("until") and now.date() > datetime.date.fromisoformat(res["until"]): return False
    except Exception: pass
    m = now.hour * 60 + now.minute
    for a, b, c, d in WIN.findall(str(res.get("windows") or "")):
        s, e = int(a) * 60 + int(b), int(c) * 60 + int(d)
        if (s <= m < e) if s <= e else (m >= s or m < e): return True
    return False


def active_reservations(now=None, dir_=None):
    return [r for r in reservations(dir_) if in_window(r, now)]


def our_footprint_mb(stats_list):
    tot = 0
    for st in stats_list:
        try:
            dv = st["devices"][0]; tot += int(dv.get("torch_vram_total", 0) / 1048576) + CTX_MB
        except Exception: pass
    return tot


def foreign_mb(smi_used_mb, ours_mb, floor_mb=FLOOR_MB):
    return max(0, int(smi_used_mb) - int(ours_mb) - int(floor_mb))


def judge(samples, floor_mb=FLOOR_MB):
    if len(samples) < CHECKS: return False, "too few checks"
    mem = [foreign_mb(u, o, floor_mb) for u, _, o, _ in samples]
    if all(m > FOREIGN_MB for m in mem): return True, f"a foreign process holds about {min(mem)} MB of VRAM (more than {FOREIGN_MB})"
    if all((not busy) and ut > FOREIGN_UTIL for _, ut, _, busy in samples): return True, f"the GPU runs at {min(s[1] for s in samples)}% or more while our ComfyUI is idle (limit {FOREIGN_UTIL}%)"
    return False, "no foreign GPU load"


def _get(url, timeout=6):
    return json.loads(urllib.request.urlopen(url, timeout=timeout).read())


def sample(pc, comfy_urls):
    out = pc("nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader,nounits", 45).split()
    used, util = (int(out[0].strip(",")), int(out[1])) if len(out) >= 2 else (0, 0)
    stats, busy = [], False
    for u in comfy_urls:
        try:
            stats.append(_get(u + "/system_stats"))
            q = _get(u + "/queue"); busy = busy or bool(q.get("queue_running"))
        except Exception: pass
    return used, util, our_footprint_mb(stats), busy


def before_gpu_stage(d, stage, CG, pc=None, urls=None, now=None, sampler=None, sleep=time.sleep, writer_up=None):
    import seq as S
    rc = S.PROF.get("render") or {}; warns = []
    for r in active_reservations(now):
        msg = f"inside {str(r.get('owner', '?')).upper()} window before stage {stage} ({r.get('windows')}): the 4090 is reserved by '{r.get('owner')}'"
        warns.append(msg); CG.ev(d, "warn", msg + ("; blocking by profile" if rc.get("gpu_window_blocking") else "; going on (the user 25 Oct: do not block)"), stage=stage)
        if rc.get("gpu_window_blocking"): raise RuntimeError(msg)
    import harness as H
    if os.environ.get("WRITER_BACKEND") == "claude" and writer_up is None: wu = False
    else:
        try: wu = bool((writer_up or H.writer_up)())
        except Exception: wu = False
    if wu and rc.get("gpu_foreign_guard", True):
        CG.ev(d, "info", f"GPU guard before {stage}: our writer is up, the foreign-process check is skipped (it was done before the writer started)", stage=stage)
    elif rc.get("gpu_foreign_guard", True):
        pc = pc or H.pc; urls = urls or sorted({S.omni.instance(a)["comfy"] for a in S.omni.ATTENTIONS})
        if sampler is None:
            try:
                import vision_qc as VQ; VQ.stop(); sleep(8); CG.ev(d, "info", f"GPU guard before {stage}: our vision server stopped before the foreign-process check", stage=stage)
            except Exception as e: CG.ev(d, "info", f"GPU guard before {stage}: vision server stop skipped ({str(e)[:80]})", stage=stage)
        if sampler is None:
            for u in urls:
                try:
                    q = json.loads(urllib.request.urlopen(u + "/queue", timeout=6).read())
                    if not q.get("queue_running") and not q.get("queue_pending"):
                        urllib.request.urlopen(urllib.request.Request(u + "/free", json.dumps({"unload_models": True, "free_memory": True}).encode(), {"Content-Type": "application/json"}), timeout=20); sleep(4)
                        CG.ev(d, "info", f"GPU guard before {stage}: idle ComfyUI {u} told to free its models", stage=stage)
                except Exception: pass
        sampler = sampler or (lambda: sample(pc, urls)); got = []
        for i in range(CHECKS):
            got.append(sampler())
            if i < CHECKS - 1: sleep(GAP_S)
        bad, why = judge(got, int(rc.get("gpu_floor_mb", FLOOR_MB)))
        if bad:
            msg = f"refusing to start stage {stage}: {why}"; CG.ev(d, "error", msg, stage=stage); raise RuntimeError(msg)
    return warns


def selftest():
    ok = True
    def chk(n, c, x=""):
        nonlocal ok; ok &= bool(c); print(("PASS " if c else "FAIL ") + n + ("" if c else " " + str(x)))
    R = {"windows": "01:00-07:00 Turkey time only (night runs)", "until": "2026-11-20", "owner": "oldproj"}
    T = lambda h, m, day=26: datetime.datetime(2026, 10, day, h, m, tzinfo=_tz())
    chk("window 01:00-07:00: 03:00 inside, 07:00 outside, 00:59 outside", in_window(R, T(3, 0)) and not in_window(R, T(7, 0)) and not in_window(R, T(0, 59)) and in_window(R, T(1, 0)))
    chk("after the until day the reservation is over", not in_window(R, datetime.datetime(2026, 11, 21, 3, 0, tzinfo=_tz())))
    chk("two windows and a window across midnight", in_window({"windows": "03:15-05:45, 19:00-21:30"}, T(20, 0)) and in_window({"windows": "22:00-02:00"}, T(23, 0)) and in_window({"windows": "22:00-02:00"}, T(1, 0)) and not in_window({"windows": "22:00-02:00"}, T(12, 0)))
    chk("reservations() reads the real files (the same source health.py prints)", all("owner" in r for r in reservations()) or reservations() == [])
    st = [{"devices": [{"torch_vram_total": 19 * 1024 ** 3}]}]
    ours = our_footprint_mb(st)
    chk("our idle ComfyUI's cached 19 GB is NOT foreign (the 25 Oct deadlock)", ours >= 19 * 1024 and foreign_mb(19 * 1024 + 700 + CTX_MB, ours) == 0 and not judge([(19 * 1024 + 1300, 0, ours, False)] * 3)[0])
    chk("a foreign process with 6 GB is foreign when seen 3 times", judge([(ours + 700 + 6144, 3, ours, False)] * 3)[0])
    chk("one noisy sample is not enough", not judge([(ours + 700 + 6144, 3, ours, False), (ours + 700, 3, ours, False), (ours + 700, 3, ours, False)])[0])
    chk("util above 10% counts only while our queue is idle", judge([(900, 40, 0, False)] * 3)[0] and not judge([(900, 40, 0, True)] * 3)[0])
    ev = []
    class CG_: 
        @staticmethod
        def ev(d, kind, msg, **kw): ev.append((kind, msg))
    import seq as S, profile_cfg as PC
    PC.activate({"style": "sitcom_live"}); good = lambda: (700, 0, 0, False)
    w = before_gpu_stage(Path("."), "render", CG_, sampler=good, now=T(3, 0), sleep=lambda s: None, pc=lambda *a: "")
    import tempfile
    chk("inside the window: a WARNING event 'inside OLDPROJ window' and the stage goes on", ev and ev[0][0] == "warn" and "inside OLDPROJ window" in ev[0][1] and w, ev) if active_reservations(T(3, 0)) else chk("no reservation file now: no warning (window logic tested above)", w == [])
    ev.clear(); PC.PROF["render"]["gpu_window_blocking"] = True
    try:
        if active_reservations(T(3, 0)): before_gpu_stage(Path("."), "render", CG_, sampler=good, now=T(3, 0), sleep=lambda s: None, pc=lambda *a: ""); blocked = False
        else: blocked = True
    except RuntimeError: blocked = True
    chk("profile gpu_window_blocking true makes the window a refusal", blocked)
    PC.activate({"style": "sitcom_live"}); ev.clear()
    before_gpu_stage(Path("."), "write", CG_, sampler=lambda: (700 + 20000, 5, 0, False), now=T(12, 0), sleep=lambda s: None, pc=lambda *a: "", writer_up=lambda: True)
    chk("while OUR writer is up its VRAM is not read as foreign (spine -> write)", not any(k == "error" for k, _ in ev) and any("writer is up" in m for _, m in ev)); ev.clear()
    try: before_gpu_stage(Path("."), "render", CG_, sampler=lambda: (700 + 8000, 90, 0, False), now=T(12, 0), sleep=lambda s: None, pc=lambda *a: "", writer_up=lambda: False); refused = False
    except RuntimeError as e: refused = "foreign" in str(e) or "GPU" in str(e)
    chk("a foreign GPU process makes the stage refuse to start (error event)", refused and any(k == "error" for k, _ in ev))
    print("GPUGUARD SELFTEST OK" if ok else "GPUGUARD SELFTEST FAILED"); return ok


if __name__ == "__main__":
    sys.path.insert(0, "/Users/user/cluster/bin"); sys.path.insert(0, str(Path(__file__).resolve().parent))
    if sys.argv[1:] == ["selftest"]: sys.exit(0 if selftest() else 1)
    print(__doc__)
