#!/usr/bin/env python3
'render_results_log.py: render results.jsonl into the table of results-log.md (plan 5.5). V3b-2c.'
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MARKER = "<!-- RESULTS-TABLE: rendered from results.jsonl by ops/render_results_log.py; do not edit below this line -->"
HEADER = ("date", "model", "arm", "data mix", "metrics vs champion", "verdict", "issues", "next idea")
MAX_CELL = 600
HEAD_DEFAULT = ("# Results log\n\nOne row per arm run per night, promoted or not. KEEP and SKIPPED rows are review "
                "material. Master: `results/results.jsonl` (append-only). Counts, ids and numbers only.\n\n")


def _f(x, nd=4):
    return "n/a" if x is None else (f"{x:.{nd}g}" if isinstance(x, float) else str(x))


def cell_data_mix(m: dict) -> str:
    if not isinstance(m, dict):
        return _f(m)
    rows = m.get("rows") or {}
    parts = []
    if rows:
        parts.append("rows " + ", ".join(f"{k} {v}" for k, v in sorted(rows.items())))
    for k, lab in (("real_min", "real min"), ("sources", "sources")):
        if m.get(k) is not None:
            parts.append(f"{lab} {m[k] if not isinstance(m[k], list) else ','.join(map(str, m[k]))}")
    parts.append(f"synthetic {_f(m.get('synthetic_pct'))}%")
    parts.append(f"replay {_f(m.get('replay_pct'))}%")
    parts.append(f"data {m.get('dataset_sha256') or '-'}")
    return "; ".join(parts)


def cell_metrics(m: dict) -> str:
    if not isinstance(m, dict):
        return _f(m)
    ci = m.get("ci95")
    parts = [f"{m.get('primary') or 'primary'}: delta {_f(m.get('delta'))}"
             + (f" CI [{_f(ci[0])}, {_f(ci[1])}]" if isinstance(ci, list) and len(ci) == 2 else " CI n/a"),
             f"MDE {_f(m.get('mde'))}"]
    v = m.get("vetoes") or {}
    if v:
        parts.append("vetoes " + ", ".join(f"{k} {s}" for k, s in sorted(v.items())))
    parts.append(f"seed-2 delta {_f(m.get('seed2_delta'))}")
    parts.append(f"candidates {_f(m.get('candidates'))}")
    return "; ".join(parts)


def cell_issues(e: dict) -> str:
    parts = [e.get("issues") or ""]
    b = e.get("budget")
    if isinstance(b, dict) and b.get("budget_min") is not None:
        parts.append(f"budget {b.get('used_min')}/{b['budget_min']} min")
    if e.get("lineage"):
        parts.append(f"lineage: {e['lineage']}")
    return "; ".join(p for p in parts if p) or "-"


def esc(s: str) -> str:
    s = str(s).replace("|", "/").replace("\n", " ").strip()
    return s if len(s) <= MAX_CELL else s[:MAX_CELL - 3] + "..."


def row(e: dict) -> str:
    cells = (e.get("date"), e.get("model"), e.get("arm"), cell_data_mix(e.get("data_mix")), cell_metrics(e.get("metrics")),
             e.get("verdict"), cell_issues(e), e.get("next_idea") or "-")
    return "| " + " | ".join(esc(c) for c in cells) + " |"


def read_results(p: Path) -> list[dict]:
    out = []
    if p.exists():
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return out


def render_table(entries: list[dict]) -> str:
    es = sorted(enumerate(entries), key=lambda ie: (str(ie[1].get("date")), ie[0]), reverse=True)
    es = [e for _, e in es]
    lines = ["| " + " | ".join(HEADER) + " |", "|" + "|".join("---" for _ in HEADER) + "|"]
    lines += [row(e) for e in es]
    if not es:
        lines.append("| - | - | - | - | - | - | no entries yet | - |")
    tally = {}
    for e in entries:
        v = str(e.get("verdict", "")).split(":")[0]
        tally[v] = tally.get(v, 0) + 1
    cand = {}
    for e in entries:
        c = (e.get("metrics") or {}).get("candidates")
        if isinstance(c, int):
            cand[e.get("model")] = max(cand.get(e.get("model"), 0), c)
    lines += ["", f"Entries: {len(entries)} (" + ", ".join(f"{k} {v}" for k, v in sorted(tally.items())) + "). "
              + ("Latest candidate count per model: " + ", ".join(f"{k} {v}" for k, v in sorted(cand.items())) + "."
                 if cand else "Candidate count: n/a.")]
    return "\n".join(lines) + "\n"


def render(results: Path, out: Path) -> int:
    head = HEAD_DEFAULT
    if out.exists():
        txt = out.read_text(encoding="utf-8")
        if MARKER in txt:
            head = txt.split(MARKER, 1)[0]
        else:
            head = txt.rstrip("\n") + "\n\n"
    entries = read_results(results)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".md.tmp")
    tmp.write_text(head + MARKER + "\n\n" + render_table(entries), encoding="utf-8")
    tmp.replace(out)
    return len(entries)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--results", default=str(ROOT / "results" / "results.jsonl"))
    ap.add_argument("--out", default=str(ROOT / "results" / "results-log.md"))
    a = ap.parse_args(argv)
    n = render(Path(a.results), Path(a.out))
    print(f"render_results_log: {n} entries -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
