import collections, datetime as dt, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
EVENTS = ROOT + "/data/events.jsonl"
SPEC = ROOT + "/logs/spec-metrics.jsonl"
FAILED_APPROVE = ("focus_moved", "text_changed", "verify_failed", "no_method")
RANK = {"A": 0, "AF": 1, "D": 2, "S": 3, "Dp": 4, "N": 5, "S0": 6, "ERR": 7, "OFF": 8}
FEW = 20


def parse(ts):
    return dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))


def classify(r):
    d = r["decision"]
    trig = r.get("trigger") or ""
    suf = trig.split(":", 1)[1] if ":" in trig else ""
    has_rw = bool((r.get("rewrite") or "").strip())
    if d == "approve":
        return "A"
    if d == "error" and suf in FAILED_APPROVE and has_rw:
        return "AF"
    if d == "deny":
        return "D" if r.get("arm") == "base" else "Dp"
    if d == "stale":
        return "S" if has_rw and "submit" in suf else "S0"
    if d == "noop":
        return "N"
    if d == "error" and suf == "offline":
        return "OFF"
    return "ERR"


def load_events():
    last = {}
    with open(EVENTS) as f:
        for line in f:
            line = line.strip()
            if line:
                r = json.loads(line)
                last[r["id"]] = r
    return sorted(last.values(), key=lambda r: r["ts"])


def build_boxes(events):
    boxes, cur = [], None
    for r in events:
        c = "TO" if r["decision"] == "timeout" else classify(r)
        t = parse(r["ts"])
        key = (r.get("app"), (r.get("original") or "").strip())
        if cur and cur["key"] == key and (t - cur["t"]).total_seconds() <= 180:
            if RANK.get(c, 9) < RANK.get(cur["c"], 9):
                cur["c"] = c
            cur["t"] = t
            continue
        cur = {"key": key, "t": t, "c": c, "app": r.get("app") or "?", "pv": r.get("prompt_version") or "none"}
        boxes.append(cur)
    return boxes


def rates(boxes):
    c = collections.Counter(b["c"] for b in boxes)
    ok = c["A"] + c["AF"]
    strict_den = ok + c["D"]
    broad_den = strict_den + c["S"]
    return {
        "n": len(boxes),
        "strict": 100.0 * ok / strict_den if strict_den else None,
        "broad": 100.0 * ok / broad_den if broad_den else None,
        "ok": ok, "sden": strict_den,
        "hidden": c["S"] + c["S0"] + c["TO"],
    }


def pct(x):
    return "   -" if x is None else f"{x:5.1f}"


def table(title, groups, limit=None):
    rows = sorted(((k, rates(v)) for k, v in groups.items()), key=lambda kv: -kv[1]["n"])
    if limit:
        rows = rows[:limit]
    print(title)
    print(f"{'':34s}{'n':>6s}{'strict%':>9s}{'broad%':>9s}{'strict ok/den':>15s}{'timeout/hidden':>16s}")
    for k, s in rows:
        few = " (few)" if s["n"] < FEW else ""
        print(f"{str(k)[:28] + few:34s}{s['n']:6d}{pct(s['strict']):>9s}{pct(s['broad']):>9s}{str(s['ok']) + '/' + str(s['sden']):>15s}{s['hidden']:16d}")
    print()


def box_end_table(since):
    counts = collections.defaultdict(collections.Counter)
    total = 0
    if os.path.exists(SPEC):
        with open(SPEC) as f:
            for line in f:
                if '"box_end"' not in line:
                    continue
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if r.get("event") != "box_end":
                    continue
                ts = r.get("ts")
                if ts and since and parse(ts) < since:
                    continue
                counts[(r.get("prompt_version") or "none") + (" thin" if r.get("thin") else "")][r.get("ended_by") or "?"] += 1
                total += 1
    if not total:
        print("box_end lines in window: 0")
        return
    cols = sorted({e for c in counts.values() for e in c})
    print(f"box_end by ended_by ({total} lines)")
    print(f"{'prompt_version':18s}" + "".join(f"{e[:16]:>17s}" for e in cols))
    for pv in sorted(counts):
        print(f"{pv:18s}" + "".join(f"{counts[pv][e]:17d}" for e in cols))
    print()
    print("judged = the user used or dismissed the rewrite; typed_on, submit and the rest say nothing about its quality; 'thin' = boxes with the thin line while typing (19:00 on)")
    print(f"{'prompt_version':18s}{'used':>7s}{'dismissed':>11s}{'judged %used':>14s}{'typed_on':>10s}{'submit':>8s}{'other':>7s}")
    for pv in sorted(counts):
        c = counts[pv]
        used = sum(v for k, v in c.items() if k.startswith("used"))
        dis = sum(v for k, v in c.items() if k.startswith("dismissed"))
        other = sum(c.values()) - used - dis - c["typed_on"] - c["submit"]
        rate = pct(100.0 * used / (used + dis)) if used + dis else "-"
        print(f"{pv:18s}{used:7d}{dis:11d}{rate:>14s}{c['typed_on']:10d}{c['submit']:8d}{other:7d}")


def run(days=7):
    events = load_events()
    now = dt.datetime.now().astimezone()
    since = now - dt.timedelta(days=days)
    boxes = [b for b in build_boxes(events) if b["t"] >= since]
    print(f"Prompt Coach approval, last {days} days ({since:%Y-%m-%d} to {now:%Y-%m-%d}), {len(boxes)} boxes")
    print("strict = (approve + failed approve) / (that + full deny); broad adds stale-past-ready-rewrite to the denominator")
    print()
    by_pv, by_app = collections.defaultdict(list), collections.defaultdict(list)
    for b in boxes:
        by_pv[b["pv"]].append(b)
        by_app[b["app"]].append(b)
    table("per prompt_version", by_pv)
    table("per app (top 10)", by_app, 10)
    box_end_table(since)
    return 0


def selfcheck():
    base = {"id": "", "app": "a", "original": "x", "rewrite": "y", "arm": "base", "trigger": "pause", "prompt_version": "v0"}
    ev = []
    for i, (d, trig, arm, ts) in enumerate([("error", "pause:focus_moved", "base", 0), ("approve", "pause", "base", 60), ("deny", "pause", "base", 500), ("stale", "pause:submit", "base", 900), ("deny", "pause", "champion", 1300)]):
        r = dict(base, id=str(i), decision=d, trigger=trig, arm=arm, ts=(dt.datetime(2026, 1, 1) + dt.timedelta(seconds=ts)).isoformat())
        ev.append(r)
    r = rates(build_boxes(ev))
    assert r["n"] == 4 and r["ok"] == 1 and r["sden"] == 2 and abs(r["broad"] - 100 / 3) < 1e-9, r
    print("selfcheck ok")


if __name__ == "__main__":
    selfcheck()
