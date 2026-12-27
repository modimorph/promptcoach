#!/usr/bin/env python3
import argparse, datetime as dt, json, subprocess, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vi_autopilot as V

OWNER_ITEMS = [
    "Labels: 30 rewriter A/B + 10 TTS pairs (8 min, from 24 Nov)",
    "Supervised shutdown test (/t 600), once, 15 min",
    "PC power-on 08:00",
]


def night_summary(raw: str | None) -> str:
    if not raw:
        return "last night: no queue state read (PC off or no run)"
    try:
        st = json.loads(raw)
    except Exception:
        return "last night: queue state unreadable"
    done = st.get("done", {})
    failed = [k for k, v in done.items() if isinstance(v, dict) and v.get("failed")]
    spent = [k for k, v in done.items() if isinstance(v, dict) and v.get("budget_end")]
    s = f"last night {st.get('period')}: {'finished' if st.get('finished') else 'NOT finished'}, {len(done)} stages, live pause {st.get('live_pause_min', 0)} min"
    if failed:
        s += f", failed: {','.join(failed)}"
    if spent:
        s += f", budget ended: {','.join(spent)}"
    if st.get("stopped"):
        s += f", stopped: {str(st['stopped'])[:60]}"
    return s


def cycle_line(model: str, raw: str | None) -> str:
    if not raw:
        return f"{model} cycle: no decision file"
    try:
        d = json.loads(raw)
    except Exception:
        return f"{model} cycle: decision file unreadable"
    s = f"{model} cycle: {d.get('verdict', '?')}"
    if d.get("verdict") == "error":
        s += " (eval failed, no verdict on the candidate)"
    if d.get("failing"):
        s += " (failing: " + ",".join(str(x) for x in d["failing"])[:80] + ")"
    data = d.get("data") or {}
    if data:
        s += "; data " + " ".join(f"{k}={v}" for k, v in data.items() if isinstance(v, (int, float)))[:80]
    if not d.get("promote_enabled"):
        s += "; promotion off"
    return s


def compose(now: dt.datetime, night_raw: str | None, state: dict, briefs: list[dict], killed: bool,
            cycles: dict | None = None) -> str:
    b = state.get("briefs", {})
    done = [k for k, v in b.items() if v.get("status") == "done"]
    parked = [k for k, v in b.items() if v.get("status") == "parked"]
    waiting = [k for k, v in b.items() if v.get("status") == "awaiting_deploy"]
    plan, tmp = [], {"briefs": {k: dict(v) for k, v in b.items()}}
    for _ in range(V.MAX_RUNS_PER_DAY):
        br, _ = V.pick(briefs, tmp)
        if not br:
            break
        plan.append(br["id"]); tmp["briefs"][br["id"]] = {"status": "done"}
    owner = [x["id"] for x in briefs if x.get("needs_owner") and b.get(x["id"], {}).get("status") != "done"]
    lines = [f"voice-improve {now:%a %d %b %H:%M}", night_summary(night_raw)] + [cycle_line(m, r) for m, r in (cycles or {}).items()] + [
             "autopilot: " + ("OFF (AUTOPILOT_OFF)" if killed else "on") + f"; done {len(done)}: {','.join(done) or '-'}; parked: {','.join(parked) or '-'}; deploy waiting: {','.join(waiting) or '-'}",
             "builds today (up to 3): " + (", ".join(plan) or "none"),
             "the user, 10 min today:"] + ["- " + x for x in OWNER_ITEMS] + (["- briefs waiting on you: " + ",".join(owner)] if owner else [])
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--dry-run", action="store_true"); a = ap.parse_args(argv)
    now = dt.datetime.now()
    if not a.dry_run and not (8 <= now.hour < 12):
        print(f"morning report: {now:%H:%M} outside 08:00-12:00, skipped"); return 0
    y = (now - dt.timedelta(days=1)).strftime("%Y%m%d")
    raw = None
    try:
        r = subprocess.run(["ssh", "pc", f"powershell -NoProfile -Command \"Get-Content -Raw C:\\cluster\\voice-improve\\state\\queue\\runs\\{y}\\state.json\""], capture_output=True, text=True, timeout=90)
        raw = r.stdout if r.returncode == 0 and r.stdout.strip() else None
    except Exception:
        pass
    cycles = {}
    for m in ("rw", "asr", "tts"):
        try:
            r = subprocess.run(["ssh", "pc", f"powershell -NoProfile -Command \"Get-Content -Raw C:\\cluster\\voice-improve\\state\\decisions\\{y}-{m}.json\""], capture_output=True, text=True, timeout=60)
            cycles[m] = r.stdout if r.returncode == 0 and r.stdout.strip() else None
        except Exception:
            cycles[m] = None
    text = compose(now, raw, V.load_state(), V.load_toml(V.AP / "briefs.toml")["brief"], V.KILL.exists(), cycles)
    print(text)
    print("send:", V.tg(text, a.dry_run))
    return 0


if __name__ == "__main__":
    sys.exit(main())
