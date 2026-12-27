import json
import re
from pathlib import Path

BOARD = Path(__file__).resolve().parent
MODELS = ("rewriter", "asr", "tts")


def load_json(p):
    try:
        return json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return {}


def load_results(p=None):
    out = []
    try:
        for ln in Path(p or BOARD / "results.jsonl").read_text().splitlines():
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            if isinstance(r, dict):
                out.append(norm_row(r))
    except OSError:
        pass
    return sorted(out, key=lambda r: (r["date"], r["model"], r["arm"]))


def _num(v):
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def norm_row(r):
    m = r.get("metrics") if isinstance(r.get("metrics"), dict) else {}
    g = lambda k: m.get(k, r.get(k))
    ci = g("ci") or [g("ci_lo"), g("ci_hi")]
    ci = [_num(x) for x in ci] if isinstance(ci, (list, tuple)) and len(ci) == 2 else [None, None]
    v0 = g("vs_day0") if isinstance(g("vs_day0"), dict) else {}
    v0ci = v0.get("ci") if isinstance(v0.get("ci"), (list, tuple)) and len(v0.get("ci")) == 2 else [None, None]
    verdict = str(r.get("verdict") or "").strip()
    mix = r.get("data_mix") if isinstance(r.get("data_mix"), dict) else {}
    vet = g("vetoes") if isinstance(g("vetoes"), dict) else {}
    arm = str(r.get("arm") or "?")
    return {"date": str(r.get("date") or "")[:10], "model": str(r.get("model") or "?").lower(), "arm": arm,
            "delta": _num(g("primary_delta")), "lo": ci[0], "hi": ci[1], "mde": _num(g("mde")), "seed2": _num(g("seed2_delta")),
            "candidates": g("candidates") if isinstance(g("candidates"), (int, float)) else None,
            "vetoes_failed": sorted(k for k, ok in vet.items() if ok is False or str(ok).lower() in ("fail", "false")),
            "vetoes_n": len(vet), "v0": _num(v0.get("delta")), "v0lo": _num(v0ci[0]), "v0hi": _num(v0ci[1]),
            "verdict": verdict, "kind": verdict.split(":")[0].strip().upper() or "?", "why": verdict.partition(":")[2].strip(),
            "mix": mix, "issues": r.get("issues"), "next": r.get("next_idea"),
            "dose": _first_int(mix.get("real_share"), mix.get("dose"), r.get("dose"), _grab(arm, r"-d(\d+)")),
            "syn": _first_int(mix.get("synthetic_share"), _grab(arm, r"^S(\d+)")),
            "replay": _first_int(mix.get("replay_share"), _grab(arm, r"^P(\d+)"))}


def _grab(s, pat):
    m = re.search(pat, s)
    return int(m.group(1)) if m else None


def _first_int(*vals):
    for v in vals:
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return int(round(v * 100)) if isinstance(v, float) and v <= 1 else int(round(v))
    return None


def mix_text(r):
    m = r["mix"]
    bits = []
    for k, lab in (("real_min", "real min"), ("real_rows", "real rows")):
        if m.get(k) is not None:
            bits.append(f"{lab} {m[k]}")
    if r["syn"] is not None:
        bits.append(f"synthetic {r['syn']}%")
    if r["replay"] is not None:
        bits.append(f"replay {r['replay']}%")
    if m.get("sources"):
        bits.append("src " + (",".join(map(str, m["sources"])) if isinstance(m["sources"], (list, tuple)) else str(m["sources"])))
    if m.get("dataset_hash"):
        bits.append("#" + str(m["dataset_hash"])[:8])
    return "; ".join(bits) or "-"


def last_night(rows):
    if not rows:
        return None, []
    d = max(r["date"] for r in rows)
    keep = {}
    for r in rows:
        if r["date"] == d:
            keep[(r["model"], r["arm"].rsplit("-s", 1)[0])] = r
    return d, sorted(keep.values(), key=lambda r: (r["model"], r["arm"]))


def verdict_counts(rows):
    c = {"PROMOTE": 0, "KEEP": 0, "SKIPPED": 0, "ABORTED": 0, "other": 0}
    for r in rows:
        c[r["kind"] if r["kind"] in c else "other"] += 1
    return c


def cpool_label(rows):
    cp = [r for r in rows if r["model"] == "asr" and r["arm"].lower().startswith("c-pool") and r["delta"] is not None]
    if not cp:
        return "C-pool: not run yet"
    c = cp[-1]
    real = [r for r in rows if r["model"] == "asr" and r["arm"].startswith("A1") and r["delta"] is not None and r["date"] == c["date"]]
    gain = (c["lo"] is not None and c["hi"] is not None and c["hi"] < 0) or (c["lo"] is None and c["delta"] < 0)
    if not gain:
        return "C-pool: no gain on its own (a gain from A1 would be personal)"
    if real and real[-1]["hi"] is not None and c["delta"] <= real[-1]["hi"]:
        return "C-pool gets the gain too: domain, not personal"
    return "C-pool gains less than A1: mostly personal"


def champion(rows, model):
    pro = [r for r in rows if r["model"] == model and r["kind"] == "PROMOTE"]
    return pro[-1] if pro else None


def _f(v, nd=3):
    return "n/a" if v is None else f"{v:+.{nd}g}"


def voice_lines(base, aa, rows):
    import mini_board as MB
    shown = {"rewriter": "guard fail rate", "asr": "WER noreg_voxpopuli", "tts": "ECAPA mean (gate clips)"}
    tables = {n.lower(): rs for n, rs, _ in MB.rows(base, aa)}
    out = []
    for m in MODELS:
        pick = next((x for x in tables.get(m, []) if x[0] == shown[m]), None)
        day0, mde, cheap = (pick[1], pick[2], pick[3]) if pick else (None, None, None)
        ch = champion(rows, m)
        nowtxt = f"champion {ch['arm']} {_f(ch['delta'])} vs prev (CI {_f(ch['lo'])}..{_f(ch['hi'])})" if ch else "champion = day 0"
        out.append(f"Voice {m}: {shown[m]} day0 {MB.f(day0)}; {nowtxt}; MDE {MB.f(mde)}; cheap {MB.f(cheap)}")
    return out


def arms_line(rows):
    d, night = last_night(rows)
    if not d:
        return "Voice arms last night: no results log yet"
    c = verdict_counts(night)
    return f"Voice arms {d}: promoted {c['PROMOTE']}, kept {c['KEEP']}, skipped {c['SKIPPED']}" + (f", aborted {c['ABORTED']}" if c["ABORTED"] else "")
