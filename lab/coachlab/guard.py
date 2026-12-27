from __future__ import annotations

import datetime as dt
import importlib.util
import json
import re
import subprocess
import time
import urllib.request
from pathlib import Path

from . import config as C

OWNER = "prompt-coach"
WIN = re.compile(r"(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})")


def tz():
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo("Europe/Istanbul")
    except Exception:
        return dt.timezone(dt.timedelta(hours=3))


def load_gpuguard(path: str):
    p = C.P(path)
    spec = importlib.util.spec_from_file_location("gpuguard", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def window_bounds(window: str, now: dt.datetime) -> tuple[dt.datetime, dt.datetime]:
    a, b, c, d = map(int, WIN.search(window).groups())
    s = now.replace(hour=a, minute=b, second=0, microsecond=0)
    e = now.replace(hour=c, minute=d, second=0, microsecond=0)
    if e <= s:
        if now < e:
            s -= dt.timedelta(days=1)
        else:
            e += dt.timedelta(days=1)
    return s, e


def in_train_window(window: str, now: dt.datetime) -> bool:
    s, e = window_bounds(window, now)
    return s <= now < e


def foreign_reservations(gg, res_dir: str, now: dt.datetime) -> list[dict]:
    return [r for r in gg.active_reservations(now, C.P(res_dir)) if str(r.get("owner", "")).lower() != OWNER]


def local_sample(comfy_urls: list[str], own_mb: int) -> tuple[int, int, int, bool]:
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,utilization.gpu", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True, timeout=30).stdout.split(",")
    used, util = int(out[0]), int(out[1])
    for u in comfy_urls:
        try:
            q = json.loads(urllib.request.urlopen(u + "/queue", timeout=5).read())
            if q.get("queue_running") or q.get("queue_pending"):
                util = max(util, 100)
        except Exception:
            pass
    return used, util, own_mb, False


def check(cfg: dict, now: dt.datetime | None = None, sampler=None, gg=None, sleep=time.sleep) -> tuple[bool, str]:
    g = cfg["guard"]
    now = now or dt.datetime.now(tz())
    if not in_train_window(cfg["period"]["train_window"], now):
        return False, "outside train window"
    gg = gg or load_gpuguard(g["gpuguard"])
    fr = foreign_reservations(gg, g["reservations_dir"], now)
    if fr:
        return False, "reserved by " + ",".join(str(r.get("owner")) for r in fr)
    sampler = sampler or (lambda: local_sample(g["comfy_urls"], int(g.get("own_mb", 0))))
    got = []
    for i in range(gg.CHECKS):
        got.append(sampler())
        if i < gg.CHECKS - 1:
            sleep(gg.GAP_S)
    bad, why = gg.judge(got)
    return (not bad), why


def wait_clear(cfg: dict, deadline: dt.datetime, log=print, now_fn=None, sleep=time.sleep, **kw) -> tuple[bool, str]:
    now_fn = now_fn or (lambda: dt.datetime.now(tz()))
    while True:
        now = now_fn()
        if now >= deadline:
            return False, "deadline reached while waiting for the GPU"
        ok, why = check(cfg, now=now, sleep=sleep, **kw)
        if ok:
            return True, why
        if why == "outside train window":
            return False, why
        log(f"guard: waiting ({why})")
        sleep(int(cfg["guard"].get("poll_s", 120)))
