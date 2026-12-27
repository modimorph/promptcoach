from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import config as C
from .ledger import Ledger


def _fmt_gate(name: str, g: dict) -> str:
    keys = [k for k in ("source", "provisional", "value", "lb95", "ub95", "champion", "n", "wins", "losses", "ties", "status") if k in g]
    return f"| {name} | {'PASS' if g.get('pass') else 'FAIL'} | " + ", ".join(f"{k}={g[k]}" for k in keys) + " |"


def render(period: str, state: dict, ledger: Ledger, data_counts: dict | None = None) -> str:
    rem = ledger.open_reminders()
    champ = ledger.champion()
    dec = ledger.decided(period)
    L = [f"# Prompt Coach report, period {period}", ""]
    L.append(f"## Open reminders: {len(rem)}")
    L += [f"- {e['id']}: {e['decision']}, failing: {', '.join(e['failing']) or '-'} {('(' + e['note'] + ')') if e.get('note') else ''}" for e in rem] or ["- none"]
    sheet = state.get("done", {}).get("judge", {}).get("sheet")
    if sheet:
        L += ["", f"## Label sheet (about 5 min): `{sheet}`", "- The challenger has no teacher-independent evidence yet. Pick A/B, download, import; the next run re-gates it."]
    for it in state.get("done", {}).get("regate", {}).get("regated", []):
        L.append(f"- Re-gate {it['period']}: {it['decision']} ({it['labels']} labels)")
    L += ["", "## Result"]
    L.append(f"- Champion now: `{champ['id']}`" + (f" (since {champ['promoted_at']})" if champ.get("promoted_at") else ""))
    if dec:
        L.append(f"- Decision: **{dec['decision']}** for `{dec.get('challenger', '-')}` (arm {dec.get('arm')}), addresses: {', '.join(dec.get('addresses') or []) or '-'}")
    else:
        L.append(f"- Decision: none recorded" + (f" (stopped: {state.get('stopped')})" if state.get("stopped") else ""))
    if dec and dec.get("gates"):
        L += ["", "| Gate | Result | Values |", "|---|---|---|"] + [_fmt_gate(k, v) for k, v in dec["gates"].items()]
    done = state.get("done", {})
    if data_counts or "datasets" in done:
        c = data_counts or done["datasets"]
        L += ["", "## Data", "- " + ", ".join(f"{k}={v}" for k, v in c.items() if not isinstance(v, dict))]
    if "teacher" in done:
        L.append("- teacher: " + ", ".join(f"{k}={v}" for k, v in done["teacher"].items() if k != "sec"))
    if "train" in done:
        t = done["train"]
        L.append(f"- train: id={t.get('id')}, rows={t.get('rows')}, steps={t.get('steps_done')}, loss={t.get('train_loss')}, stopped_by_deadline={t.get('stopped_by_deadline')}")
    L += ["", "## Stages", "| Stage | Seconds |", "|---|---|"] + [f"| {k} | {v.get('sec', '-')} |" for k, v in done.items()]
    L += ["", f"- Attempts: {state.get('attempts', 0)}; finished: {bool(state.get('finished'))}; stopped: {state.get('stopped', '-')}"]
    if state.get("errors"):
        L += ["", "## Errors"] + [f"- {e['stage']}: {e['error']}" for e in state["errors"]]
    return "\n".join(L) + "\n"


def write(cfg: dict, period: str, state: dict, ledger: Ledger) -> Path:
    out = C.P(cfg["paths"]["state_dir"]) / "reports" / f"{period}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render(period, state, ledger))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--period", required=True)
    ap.add_argument("--config")
    a = ap.parse_args(argv)
    cfg = C.load(a.config)
    sd = C.P(cfg["paths"]["state_dir"])
    sp = sd / "runs" / a.period / "state.json"
    state = json.loads(sp.read_text()) if sp.exists() else {}
    print(write(cfg, a.period, state, Ledger(sd)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
