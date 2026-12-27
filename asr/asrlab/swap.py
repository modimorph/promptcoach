import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import asrclient, metrics

ROOT = Path(os.environ.get("ASR_MODELS", Path.home() / "cluster/prompt-coach/asr/models"))
LABEL = "com.owner.mlx-audio-stt"
SNAP_GLOB = ".cache/huggingface/hub/models--mlx-community--Qwen3-ASR-1.7B-8bit/snapshots/*"
LOG = Path.home() / "cluster/prompt-coach/logs/asr-swap.log"
INIT_LUA = Path.home() / ".hammerspoon/init.lua"


def log(msg: str):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    line = f"{time.strftime('%F %T %z')} {msg}"
    with open(LOG, "a") as f:
        f.write(line + "\n")
    print(line)


def kickstart(label: str = LABEL) -> None:
    subprocess.run(["launchctl", "kickstart", "-k", f"gui/{os.getuid()}/{label}"], check=True, timeout=30)


def flip(link: Path, target: Path) -> None:
    tmp = link.with_name(link.name + ".tmp")
    if tmp.is_symlink() or tmp.exists():
        tmp.unlink()
    os.symlink(target, tmp)
    os.replace(tmp, link)


def valid_model(d: Path) -> bool:
    return (d / "model.safetensors").exists() and (d / "config.json").exists()


def init(models: Path = ROOT) -> Path:
    snaps = sorted(Path.home().glob(SNAP_GLOB))
    if not snaps:
        raise SystemExit("HF snapshot of the MLX model not found")
    base = models / "base"
    if not base.exists():
        base.mkdir(parents=True)
        for f in snaps[-1].iterdir():
            if not f.name.startswith("."):
                os.symlink(f.resolve(), base / f.name)
    cur = models / "current"
    if not cur.is_symlink():
        flip(cur, base)
    return cur


def wait_server(timeout: float = 120, model: str | None = None, warm: Path | None = None) -> float:
    import urllib.request
    t0 = time.time()
    last = None
    while time.time() - t0 < timeout:
        try:
            if warm:
                asrclient.transcribe(warm, model=model, timeout=60)
            else:
                urllib.request.urlopen("http://127.0.0.1:8790/v1/models", timeout=5).read()
            return time.time() - t0
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(0.5)
    raise RuntimeError(f"server not ready after {timeout} s: {last}")


def smoke(items: list[dict], model: str, transcribe=None) -> dict:
    transcribe = transcribe or (lambda a: asrclient.transcribe(Path(a), model=model)["text"])
    hyps = [transcribe(it["audio"]) for it in items]
    w = metrics.wer([it["expect"] for it in items], hyps) if items else 0.0
    return {"n": len(items), "wer_vs_expected": w, "pass": w <= 0.01}


def swap(new: Path, models: Path = ROOT, expect: list[dict] | None = None, idle=asrclient.wait_idle, kick=kickstart,
         ready=wait_server, smoke_fn=smoke, warm: Path | None = None) -> dict:
    if not valid_model(new):
        raise SystemExit(f"not a model dir: {new}")
    cur = models / "current"
    old = cur.resolve()
    if idle and not idle():
        return {"swapped": False, "why": "Hammerspoon busy; retry later"}
    t0 = time.time()
    flip(models / "previous", old)
    flip(cur, new)
    kick()
    ready_s = ready(model=str(cur), warm=warm)
    res = {"swapped": True, "from": str(old), "to": str(new), "ready_s": round(ready_s, 1)}
    if expect:
        s = smoke_fn(expect, str(cur))
        res["smoke"] = s
        if not s["pass"]:
            res.update(rolled_back=True, rollback=rollback(models, kick=kick, ready=ready, warm=warm))
    res["secs"] = round(time.time() - t0, 1)
    if not res.get("rolled_back") and (models / "base").exists() and old != (models / "base").resolve():
        flip(models / "previous", (models / "base").resolve())
        res["previous"] = "base"
    log(f"swap {json.dumps(res)}")
    res["pruned"] = prune(models)
    return res


def rollback(models: Path = ROOT, kick=kickstart, ready=wait_server, warm: Path | None = None) -> dict:
    prev = models / "previous"
    if not prev.is_symlink():
        raise SystemExit("no previous model to roll back to")
    t0 = time.time()
    cur_target = (models / "current").resolve()
    flip(models / "current", prev.resolve())
    flip(prev, cur_target)
    kick()
    ready_s = ready(model=str(models / "current"), warm=warm)
    res = {"rolled_back_to": str((models / "current").resolve()), "secs": round(time.time() - t0, 1),
           "ready_s": round(ready_s, 1)}
    log(f"rollback {json.dumps(res)}")
    return res


def prune(models: Path = ROOT) -> list[str]:
    keep = {"base", "current", "previous"}
    live = {(models / k).resolve() for k in ("current", "previous") if (models / k).is_symlink()}
    gone = []
    for d in models.iterdir():
        if d.name in keep or d.is_symlink() or not d.is_dir() or d.resolve() in live or d.name.endswith(".tmp"):
            continue
        shutil.rmtree(d); gone.append(d.name)
    return gone


def apply_init_lua(current: Path, dry: bool = False, path: Path = INIT_LUA) -> str:
    t = path.read_text()
    m = re.search(r'(local\s+STT_MODEL\s*=\s*")([^"]+)(")', t)
    if not m:
        raise SystemExit("STT_MODEL line not found in init.lua")
    if m.group(2) == str(current):
        return m.group(2)
    if not dry:
        bak = path.with_name("init.lua.pre-asr-swap.bak")
        if not bak.exists():
            shutil.copy2(path, bak)
        path.write_text(t[: m.start(2)] + str(current) + t[m.end(2):])
    return m.group(2)


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init"); i.add_argument("--apply-init-lua", action="store_true")
    s = sub.add_parser("swap"); s.add_argument("model_dir"); s.add_argument("--expect", help="json list {audio, expect}")
    s.add_argument("--warm", help="a short wav to warm the new model")
    rb = sub.add_parser("rollback"); rb.add_argument("--warm")
    sub.add_parser("status"); sub.add_parser("nightly")
    a = ap.parse_args(argv)
    if a.cmd == "init":
        cur = init()
        print(f"current -> {cur.resolve()}")
        if a.apply_init_lua:
            old = apply_init_lua(cur)
            print(f"init.lua STT_MODEL: {old} -> {cur}")
            if asrclient.wait_idle(max_wait=300):
                subprocess.run(["hs", "-c", "hs.reload()"], timeout=20)
                kickstart(); print(f"server ready in {wait_server(model=str(cur)):.1f} s")
    elif a.cmd == "swap":
        exp = json.loads(Path(a.expect).read_text()) if a.expect else None
        print(json.dumps(swap(Path(a.model_dir).resolve(), expect=exp, warm=Path(a.warm) if a.warm else None), indent=1))
    elif a.cmd == "rollback":
        print(json.dumps(rollback(warm=Path(a.warm) if a.warm else None), indent=1))
    elif a.cmd == "status":
        for k in ("current", "previous"):
            p = ROOT / k
            print(f"{k}: {p.resolve() if p.is_symlink() else '-'}")
    elif a.cmd == "nightly":
        rep = ROOT.parent / "reports/latest.json"
        d = json.loads(rep.read_text()) if rep.exists() else {}
        if (d.get("last_gate") or {}).get("decision") != "promote":
            log("nightly: no promotion, nothing to swap"); return 0
        log("nightly: promotion found; merge + parity + swap stay manual in week 1 (the user's approval per swap)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
