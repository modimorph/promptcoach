#!/usr/bin/env python3
import json, os, pathlib, datetime
R = pathlib.Path(__file__).parent / "runs"
out = {"updated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"), "source": "stream/selftest.py (Siri voice, quick set, BlackHole)", "presets": {}}
for p in ("smooth", "fast", "interp", "strong", "raw"):
    import time as _t
    cutoff = _t.mktime(_t.strptime(os.environ.get("PRESETS_SINCE", "2026-11-21 18:30"), "%Y-%m-%d %H:%M"))
    c = sorted([f for f in R.glob(f"self_P_{p}_*/score.json") if f.stat().st_mtime >= cutoff], key=lambda f: f.stat().st_mtime)
    if not c:
        continue
    good = [f for f in c if p == "raw" or json.loads(f.read_text())["res"]["fallbacks"] <= 0.5 * max(1, json.loads(f.read_text())["res"]["chunks"])]
    link_failed = not good
    c = good or c
    r = json.loads(c[-1].read_text())["res"]
    out["presets"][p] = {"lag_p50_ms": r["lag_end_p50"], "ear_voice_span_p50_ms": r["evs_p50"], "b2plus_rate": r["b2up_rate"],
                         "meaning_ok": r["meaning_ok"], "stutters": r.get("stutter250"), "gaps_over_600": r["gaps600"],
                         "fillers_kept": f"{r.get('fillers_heard', r.get('fillers_voiced'))}/{r['fillers_in']}", "start_lat_p50_ms": r.get("start_lat_p50"), "fallbacks": r["fallbacks"], "chunks": r["chunks"],
                         "run": c[-1].parent.name, "when": r["when"], "link_failed": link_failed,
                         "pc_rtt_ms": (c[-1].parent.name.split("_rtt")[-1] if "_rtt" in c[-1].parent.name else "n/a")}
(pathlib.Path(__file__).parent / "presets_measured.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out["presets"]))
