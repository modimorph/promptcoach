from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import sys
from pathlib import Path

from . import config as C
from . import guard as G
from . import schema
from .harvest import read_jsonl
from .ledger import Ledger

DEFAULT_OUT = "~/cluster/prompt-coach/docs/dashboard.html"


def _json(p: Path) -> dict:
    try:
        return json.loads(p.read_text())
    except Exception:
        return {}


def _period_start(period: str) -> dt.datetime | None:
    try:
        return dt.datetime.strptime(period.split("-", 1)[1], "%Y%m%d%H%M")
    except Exception:
        return None


def _pct(x) -> str:
    return "-" if x is None else f"{100 * x:.0f}%"


def gate_summary(gates: dict) -> list[str]:
    out = []
    q = gates.get("quality")
    if q:
        bit = f"quality {'PASS' if q.get('pass') else 'FAIL'} [{q.get('source', '?')}]"
        if q.get("lb95") is not None:
            bit += f" lb95={q['lb95']}"
        out.append(bit)
    a = gates.get("approval")
    if a:
        out.append("approval " + (a.get("status") or f"{'PASS' if a.get('pass') else 'FAIL'} lb95={a.get('lb95')}, n={a.get('n')}"))
    m = gates.get("meaning_guard")
    if m:
        out.append(f"guard fail {_pct(m.get('value'))} (champ {_pct(m.get('champion'))})")
    k = gates.get("keep_items")
    if k and k.get("value") is not None:
        out.append(f"keep {_pct(k['value'])}")
    ln = gates.get("length")
    if ln:
        out.append(f"len x{ln.get('value')}")
    return out


def collect(cfg: dict, last: int = 7) -> list[dict]:
    sd = C.P(cfg["paths"]["state_dir"])
    dd = C.P(cfg["paths"]["data_dir"])
    L = Ledger(sd)
    entries = L.entries()
    by_period = {e["period"]: e for e in entries if e.get("type") == "decision"}
    events = []
    for e in read_jsonl(dd / "clean" / "events.jsonl"):
        try:
            events.append((schema.parse_ts(e["ts"]), e))
        except Exception:
            pass
    runs = sorted(p for p in (sd / "runs").glob("*/state.json"))
    rows, champ = [], "base"
    prev_end = None
    for sp in runs:
        st = _json(sp)
        period = st.get("period") or sp.parent.name
        done = st.get("done", {})
        gate = _json(sp.parent / "gate.json")
        dec = by_period.get(period)
        for it in done.get("regate", {}).get("regated", []):
            if it.get("decision") == "promote":
                pe = by_period.get(f"{it['period']}-regate")
                champ = (pe or {}).get("challenger", champ)
        if dec and dec["decision"] == "promote":
            champ = dec.get("challenger", champ)
        started = _period_start(period)
        day_ev = []
        if started:
            lo = started - dt.timedelta(hours=24)
            day_ev = [e for t, e in events if lo <= t.astimezone(G.tz()).replace(tzinfo=None) < started]
        labelled = [e for e in day_ev if e["decision"] in ("approve", "deny", "edit")]
        approve = sum(e["decision"] == "approve" for e in labelled) / len(labelled) if labelled else None
        lats = sorted(e["latency_ms"] for e in day_ev)
        notes = []
        if st.get("attempts", 1) > 1 and st.get("errors"):
            notes.append(f"crash in {st['errors'][-1]['stage']}, resumed (attempt {st['attempts']})")
        if str(st.get("stopped", "")).startswith(("guard", "deadline")):
            notes.append("gpuguard block: " + str(st["stopped"])[:80])
        elif st.get("stopped"):
            notes.append("stopped: " + str(st["stopped"])[:80])
        for it in done.get("regate", {}).get("regated", []):
            notes.append(f"re-gate of {it['period'][:6]}: {it['decision']} ({it['labels']} labels)")
        if done.get("judge", {}).get("sheet"):
            notes.append("label sheet written")
        rem = st.get("open_reminders") or []
        if rem:
            notes.append(f"{len(rem)} open reminder(s) shown")
        d = done.get("datasets", {})
        rows.append({
            "period": period, "date": started.strftime("%Y-%m-%d") if started else "?",
            "prompts": done.get("inputs", {}).get("prompts"), "teacher_ok": d.get("teacher_ok"),
            "events_train": d.get("events_train"), "events_heldout": d.get("events_heldout"), "events_day": len(day_ev),
            "arm": done.get("choose_arm", {}).get("arm") or "-", "rows": done.get("train", {}).get("rows"),
            "gates": gate_summary(gate.get("gates", {})), "failing": gate.get("failing", []),
            "decision": (dec or {}).get("decision") or ("blocked" if st.get("stopped") else "none"),
            "champion": champ, "approve": approve, "latency_p50": lats[len(lats) // 2] if lats else None,
            "latency_p95": lats[int(0.95 * (len(lats) - 1))] if lats else None, "n_labelled": len(labelled),
            "notes": notes, "finished": bool(st.get("finished")),
        })
    return rows[-last:]


CSS = """
:root{--bg:#fafaf7;--fg:#1d1d1b;--mut:#6b6b66;--line:#dcdcd4;--card:#fff;--ok:#1b7a43;--bad:#b3261e;--warn:#9a6700;--acc:#2f5d9e}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#161614;--fg:#ecece6;--mut:#9a9a92;--line:#33332f;--card:#1f1f1c;--ok:#5fbf86;--bad:#f0817a;--warn:#e0b252;--acc:#8fb4ea}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.45 system-ui,sans-serif;padding:16px}
h1{font-size:20px;margin:0 0 4px}.sub{color:var(--mut);margin:0 0 16px}.banner{background:var(--card);border:1px solid var(--warn);color:var(--warn);padding:8px 12px;border-radius:6px;margin:0 0 14px}
.cards{display:flex;gap:10px;flex-wrap:wrap;margin:0 0 16px}.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:10px 14px;min-width:120px}
.card b{display:block;font-size:20px}.card span{color:var(--mut);font-size:12px}
.wrap{overflow-x:auto;border:1px solid var(--line);border-radius:8px;background:var(--card)}
table{border-collapse:collapse;width:100%;min-width:1100px}th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{font-size:12px;color:var(--mut);font-weight:600;white-space:nowrap}tr:last-child td{border-bottom:0}
.tag{display:inline-block;padding:1px 8px;border-radius:10px;font-weight:600;font-size:12px;border:1px solid currentColor}
.promote{color:var(--ok)}.reject,.error{color:var(--bad)}.blocked,.none,.skipped{color:var(--warn)}
.m{font-variant-numeric:tabular-nums}.g{display:block;color:var(--mut);font-size:12px}.n{display:block;color:var(--warn);font-size:12px}
code{font-size:12px}
"""


def render(rows: list[dict], label: str = "", generated: str = "") -> str:
    E = html.escape
    promos = sum(r["decision"] == "promote" for r in rows) + sum(1 for r in rows for n in r["notes"] if n.startswith("re-gate") and "promote" in n)
    rejs = sum(r["decision"] == "reject" for r in rows)
    appr = [r["approve"] for r in rows if r["approve"] is not None]
    lat = [r["latency_p50"] for r in rows if r["latency_p50"] is not None]
    cards = [("Nights", len(rows)), ("Promotions", promos), ("Rejections", rejs),
             ("Approve rate (last)", _pct(appr[-1]) if appr else "-"), ("Latency p50 (last)", f"{lat[-1]} ms" if lat else "-"),
             ("Champion", rows[-1]["champion"][-18:] if rows else "base")]
    body = []
    for r in rows:
        gates = "".join(f'<span class="g">{E(g)}</span>' for g in r["gates"]) or '<span class="g">no gate run</span>'
        notes = "".join(f'<span class="n">{E(n)}</span>' for n in r["notes"])
        data = (f'prompts {r["prompts"] if r["prompts"] is not None else "-"}<span class="g">teacher ok {r["teacher_ok"] if r["teacher_ok"] is not None else "-"}'
                f' | events train {r["events_train"] if r["events_train"] is not None else "-"} / held-out {r["events_heldout"] if r["events_heldout"] is not None else "-"}'
                f' | train rows {r["rows"] if r["rows"] is not None else "-"}</span>')
        body.append(
            f'<tr><td class="m"><b>{E(r["date"])}</b><span class="g">{E(r["period"][:6])}</span></td><td class="m">{data}</td>'
            f'<td>{E(r["arm"])}</td><td>{gates}</td><td><span class="tag {E(r["decision"])}">{E(r["decision"])}</span>{notes}</td>'
            f'<td class="m"><code>{E(r["champion"])}</code></td>'
            f'<td class="m">{_pct(r["approve"])}<span class="g">{r["n_labelled"]} labelled of {r["events_day"]}</span></td>'
            f'<td class="m">{"-" if r["latency_p50"] is None else str(r["latency_p50"]) + " ms"}'
            f'<span class="g">p95 {"-" if r["latency_p95"] is None else str(r["latency_p95"]) + " ms"}</span></td></tr>')
    banner = f'<div class="banner">{E(label)}</div>' if label else ""
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Prompt Coach Weekly</title><style>{CSS}</style></head><body>
<h1>Prompt Coach: weekly loop</h1><p class="sub">One row per night. Generated {E(generated)}. Counts and scores only, no prompt text.</p>{banner}
<div class="cards">{''.join(f'<div class="card"><b>{E(str(v))}</b><span>{E(k)}</span></div>' for k, v in cards)}</div>
<div class="wrap"><table><thead><tr><th>Night</th><th>Data</th><th>Arm</th><th>Gate metrics</th><th>Decision</th><th>Champion</th><th>Approve rate (popup)</th><th>Latency</th></tr></thead>
<tbody>{''.join(body)}</tbody></table></div></body></html>"""


def generate(cfg: dict, out: str | Path | None = None, last: int = 7, label: str = "") -> Path:
    rows = collect(cfg, last)
    p = C.P(str(out or DEFAULT_OUT))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(render(rows, label, dt.datetime.now().astimezone().isoformat(timespec="minutes")), encoding="utf-8")
    return p


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--config")
    ap.add_argument("--out", default=DEFAULT_OUT)
    ap.add_argument("--last", type=int, default=7)
    ap.add_argument("--label", default="")
    a = ap.parse_args(argv)
    print(generate(C.load(a.config), a.out, a.last, a.label))
    return 0


if __name__ == "__main__":
    sys.exit(main())
