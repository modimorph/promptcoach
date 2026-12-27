#!/usr/bin/env python3
import argparse
import html
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import boardlib as BL  # noqa: E402
import mini_board as MB  # noqa: E402

E = html.escape
INK, MUT, ACC, BAND, BAD = "#1f2933", "#6b7280", "#2563eb", "#dbeafe", "#b91c1c"


def fmt(v, nd=3):
    return "-" if v is None else f"{v:+.{nd}g}"


def chart(title, pts, xlab, ylab="delta (negative WER / positive win = better, see model)", note=""):
    pts = [p for p in pts if p.get("y") is not None]
    if not pts:
        return f"<div class=ch><b>{E(title)}</b><div class=n>no points yet</div></div>"
    W, H, L, R, T, B = 560, 230, 52, 14, 14, 40
    xs = sorted({p["x"] for p in pts})
    xp = (lambda x: L + (W - L - R) * (0.5 if len(xs) == 1 else (xs.index(x) / (len(xs) - 1))))
    vals = [0.0] + [v for p in pts for v in (p["y"], p.get("lo"), p.get("hi")) if v is not None]
    mde = max([p.get("mde") or 0 for p in pts] + [0])
    vals += [mde, -mde]
    lo, hi = min(vals), max(vals)
    pad = (hi - lo) * 0.1 or 0.1
    lo, hi = lo - pad, hi + pad
    yp = lambda y: T + (H - T - B) * (hi - y) / (hi - lo)
    s = [f"<svg viewBox='0 0 {W} {H}' width='{W}' height='{H}' role=img aria-label='{E(title)}'>"]
    if mde:
        s.append(f"<rect x={L} y={yp(mde):.1f} width={W - L - R} height={yp(-mde) - yp(mde):.1f} fill='{BAND}'><title>MDE band: +-{mde:.3g}</title></rect>")
    s.append(f"<line x1={L} x2={W - R} y1={yp(0):.1f} y2={yp(0):.1f} stroke='{INK}' stroke-dasharray='4 3'/><text x={L - 6} y={yp(0) + 4:.1f} text-anchor=end font-size=11 fill='{INK}'>day 0</text>")
    for k in (hi, lo):
        s.append(f"<text x={L - 6} y={yp(k) + 4:.1f} text-anchor=end font-size=10 fill='{MUT}'>{k:.2g}</text>")
    for p in pts:
        x, y = xp(p["x"]), yp(p["y"])
        col = ACC if p.get("kind") == "PROMOTE" else (MUT if p.get("kind") == "KEEP" else BAD)
        if p.get("lo") is not None and p.get("hi") is not None:
            s.append(f"<line x1={x:.1f} x2={x:.1f} y1={yp(p['lo']):.1f} y2={yp(p['hi']):.1f} stroke='{col}' stroke-width=2/>")
        tip = E(p.get("tip", ""))
        if p.get("kind") == "PROMOTE":
            s.append(f"<path d='M{x:.1f} {y - 7:.1f} l7 7 l-7 7 l-7 -7 z' fill='{col}'><title>{tip}</title></path>")
        else:
            s.append(f"<circle cx={x:.1f} cy={y:.1f} r=4.5 fill='{'#fff' if p.get('kind') == 'KEEP' else col}' stroke='{col}' stroke-width=2><title>{tip}</title></circle>")
    for x in xs:
        s.append(f"<text x={xp(x):.1f} y={H - 22} text-anchor=middle font-size=10 fill='{MUT}'>{E(xlab(x))}</text>")
    s.append(f"<text x={(L + W - R) / 2:.0f} y={H - 4} text-anchor=middle font-size=10 fill='{MUT}'>{E(ylab)}</text></svg>")
    return f"<div class=ch><b>{E(title)}</b>{''.join(s)}<div class=n>{E(note)}</div></div>"


def night_pts(rows, model):
    rs = [r for r in rows if r["model"] == model and r["delta"] is not None and r["kind"] in ("PROMOTE", "KEEP")]
    days = sorted({r["date"] for r in rs})
    use_v0 = any(r["v0"] is not None for r in rs)
    pts = [{"x": days.index(r["date"]), "date": r["date"], "y": r["v0"] if use_v0 else r["delta"], "lo": r["v0lo"] if use_v0 else r["lo"],
            "hi": r["v0hi"] if use_v0 else r["hi"], "mde": r["mde"], "kind": r["kind"],
            "tip": f"{r['date']} {r['arm']} {r['verdict']} delta {fmt(r['delta'])}"} for r in rs]
    return pts, days, ("vs day 0" if use_v0 else "vs the champion of that night (no vs-day-0 field in the log yet)")


def curve(rows, model, key, title, xname):
    rs = [r for r in rows if r["model"] == model and r[key] is not None and r["delta"] is not None and r["kind"] not in ("SKIPPED", "ABORTED")]
    if not rs:
        return f"<div class=ch><b>{E(title)}</b><div class=n>no runs yet</div></div>"
    pts = [{"x": r[key], "y": r["delta"], "lo": r["lo"], "hi": r["hi"], "mde": r["mde"], "kind": r["kind"],
            "tip": f"{r['arm']} {r['date']} delta {fmt(r['delta'])}"} for r in sorted(rs, key=lambda r: (r[key], r["date"]))]
    return chart(title, pts, lambda x: f"{x}%", ylab=f"delta by {xname}", note=f"{len(rs)} runs; bars = 95% CI; shaded = MDE")


def results_table(rows):
    d, night = BL.last_night(rows)
    if not d:
        return "<p class=n>No results log yet (queue/results.py has not written results.jsonl).</p>"
    h = [f"<p class=n>Last night in the log: {E(d)}. One row per arm. Counts: " + ", ".join(f"{k} {v}" for k, v in BL.verdict_counts(night).items() if v) + "</p>",
         "<table><tr><th>model<th>arm<th>verdict<th>delta [95% CI]<th>MDE<th>seed 2<th>vetoes failed<th>candidates<th>data mix<th>issues</tr>"]
    for r in night:
        ci = f"[{fmt(r['lo'])}, {fmt(r['hi'])}]" if r["lo"] is not None else "-"
        cls = {"PROMOTE": "ok", "KEEP": "", "SKIPPED": "mut", "ABORTED": "bad"}.get(r["kind"], "")
        v = E(r["kind"]) + (": " + E(r["why"]) if r["why"] else "")
        iss = r["issues"] if isinstance(r["issues"], (int, float)) else (len(r["issues"]) if isinstance(r["issues"], (list, tuple)) else (1 if r["issues"] else 0))
        h.append(f"<tr class='{cls}'><td>{E(r['model'])}<td>{E(r['arm'])}<td>{v}<td>{fmt(r['delta'])} {ci}<td>{fmt(r['mde'])}<td>{fmt(r['seed2'])}"
                 f"<td>{E(', '.join(r['vetoes_failed']) or ('none' if r['vetoes_n'] else '-'))}<td>{'-' if r['candidates'] is None else int(r['candidates'])}"
                 f"<td>{E(BL.mix_text(r))}<td>{iss}</tr>")
    h.append("</table>")
    return "".join(h)


def model_block(name, key, rs, status, rows):
    h = [f"<h2>{name}</h2>"]
    ch = BL.champion(rows, key)
    h.append(f"<p class=n>Champion: {E(ch['arm']) + ' (promoted ' + E(ch['date']) + ')' if ch else 'day 0 (no promotion yet)'}.</p>")
    h.append("<table><tr><th>metric<th>day 0 (champion)<th>MDE (A/A)<th>cheap baseline</tr>")
    for m, d, e, c in rs:
        h.append(f"<tr><td>{E(m)}<td>{MB.f(d)}<td>{MB.f(e)}<td>{MB.f(c)}</tr>")
    h.append("</table>")
    if status:
        h.append(f"<p class=n>cheap baseline status: {E(str(status))}</p>")
    pts, days, what = night_pts(rows, key)
    h.append(chart(f"{name}: nightly points {what}", pts, lambda x: days[x][5:] if x < len(days) else "", note="diamond = promoted (champion), hollow = kept, bars = 95% CI, shaded = MDE band, dashed = day 0"))
    return "".join(h)


CSS = ("body{font:14px system-ui;margin:24px;max-width:1000px;color:#1f2933}table{border-collapse:collapse;margin:10px 0 18px;width:100%}"
       "td,th{border:1px solid #ccc;padding:4px 8px;text-align:left}th{background:#f3f3f3}h2{margin:22px 0 0}.n{color:#6b7280;font-size:12px}"
       ".ch{display:inline-block;vertical-align:top;margin:8px 12px 8px 0}tr.ok td{background:#ecfdf5}tr.bad td{background:#fef2f2}tr.mut td{color:#6b7280}")


def build(base, aa, rows):
    h = ["<!doctype html><meta charset=utf-8><title>voice-improve board</title>", f"<style>{CSS}</style>", "<h1>voice-improve: scoreboard</h1>",
         f"<p class=n>Baselines updated {E(str(base.get('updated', 'never')))}. Day 0 = the champion on the gate sets. MDE = the A/A noise floor: a gain smaller than it is not counted. "
         "Cheap = no-training baseline. '-' = not measured yet. Numbers and ids only, no transcripts.</p>"]
    prov = (base.get("day0") or {}).get("provenance") or {}
    if prov:
        h.append(f"<p class=n>sets {E(str(prov.get('sets_sha256'))[:12])} / manifest {E(str(prov.get('manifest_sha256'))[:12])} / protocol {E(str(prov.get('protocol_sha256'))[:12])}</p>")
    for (name, rs, status), key in zip(MB.rows(base, aa), BL.MODELS):
        h.append(model_block(name, key, rs, status, rows))
    h.append("<h2>Results log: last night</h2>" + results_table(rows))
    h.append("<h2>ASR controls and curves</h2>")
    h.append(f"<p><b>{E(BL.cpool_label(rows))}</b></p>")
    h.append(curve(rows, "asr", "dose", "Dose-response: real data 25/50/100%", "% of the real data"))
    h.append(curve(rows, "asr", "syn", "Synthetic share 0/25/50/75%", "% synthetic minutes"))
    h.append(curve(rows, "asr", "replay", "General replay 0/10/25%", "% replay minutes"))
    return "\n".join(h)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(BL.BOARD / "index.html"))
    ap.add_argument("--base", default=str(BL.BOARD / "baselines.json"))
    ap.add_argument("--aa", default=str(BL.BOARD / "aa.json"))
    ap.add_argument("--results", default=str(BL.BOARD / "results.jsonl"))
    a = ap.parse_args()
    Path(a.out).write_text(build(BL.load_json(a.base), BL.load_json(a.aa), BL.load_results(a.results)), encoding="utf-8")
    print("wrote", a.out)
