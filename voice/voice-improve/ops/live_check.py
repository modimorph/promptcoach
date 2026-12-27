#!/usr/bin/env python3
import argparse, json, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GUARD_MARGIN = 0.02
P90_MARGIN_MS = 20.0


def rows(p: Path):
    out = []
    if p.exists():
        for l in p.read_text().splitlines():
            try:
                out.append(json.loads(l))
            except Exception:
                pass
    return out


def evaluate(promo_ts: float, tele: list, now: float):
    before = [r for r in tele if promo_ts - 3 * 86400 <= r["ts"] < promo_ts]
    after = [r for r in tele if promo_ts <= r["ts"] <= now]
    if len(before) < 20 or len(after) < 20:
        return "nodata", {"before": len(before), "after": len(after)}

    def rate(rs): return sum(r.get("guard_fail", 0) for r in rs) / len(rs)

    def p90(rs):
        v = sorted(r["p90_ms"] for r in rs if "p90_ms" in r)
        return v[int(0.9 * (len(v) - 1))] if v else 0.0
    d = {"guard_before": round(rate(before), 4), "guard_after": round(rate(after), 4),
         "p90_before": p90(before), "p90_after": p90(after), "n_before": len(before), "n_after": len(after)}
    worse = d["guard_after"] - d["guard_before"] > GUARD_MARGIN or d["p90_after"] - d["p90_before"] > P90_MARGIN_MS
    return ("worse" if worse else "ok"), d


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--now", type=float, default=None)
    ap.add_argument("--ledger", default="/mnt/c/cluster/voice-improve/state/promotions.jsonl")
    ap.add_argument("--telemetry", default="/mnt/c/cluster/voice-improve/state/telemetry.jsonl")
    a = ap.parse_args(argv)
    now = a.now or time.time()
    msgs, rollback = [], False
    recent = [r for r in rows(Path(a.ledger)) if now - 18 * 3600 - 86400 <= r.get("ts", 0) <= now]
    if not recent:
        print("live check: no promotion last night, nothing to check")
        return 0
    for pr in recent:
        verdict, d = evaluate(pr["ts"], rows(Path(a.telemetry)), now)
        print(f"live check {pr.get('model')}/{pr.get('id')}: {verdict} {d}")
        if verdict == "worse":
            rollback = True
            msgs.append(f"live check: {pr.get('model')} promotion {pr.get('id')} is WORSE ({d}). Rolling back.")
        elif verdict == "nodata":
            msgs.append(f"live check: {pr.get('model')} promotion {pr.get('id')}: not enough telemetry ({d}). No rollback.")
        else:
            msgs.append(f"live check: {pr.get('model')} promotion {pr.get('id')} holds ({d}).")
    if rollback:
        pj = ROOT / "queue" / "promote.py"
        if a.dry_run:
            msgs.append("dry run: would call promote.py --rollback")
        elif pj.exists():
            r = subprocess.run([sys.executable, str(pj), "--rollback"], capture_output=True, text=True, timeout=600)
            msgs.append(f"rollback rc={r.returncode}")
        else:
            msgs.append("ROLLBACK NEEDED but queue/promote.py does not exist yet (V3b-2). the user: manual rollback.")
    text = "voice-improve 08:30 " + " | ".join(msgs)
    if a.dry_run:
        print("dry run text:", text)
    else:
        sys.path.insert(0, str(ROOT / "power"))
        import tg_send
        print("telegram:", tg_send.send(text)[1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
