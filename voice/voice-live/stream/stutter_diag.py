#!/usr/bin/env python3
import json, sys, pathlib
R = pathlib.Path(sys.argv[1])
sc = json.loads((R / "score.json").read_text())
tr = json.loads((R / "mixer_trace.json").read_text())["rows"]
tj = json.loads((R / "transcript.json").read_text())
ph = {p["id"]: p for p in tj["phrases"]}
for a, d in sc["talk_gaps"]:
    rows = [r for r in tr if a <= r[0] <= a + d]
    if not rows:
        print(f"{a:7.2f} {d:.2f}s  no trace"); continue
    emp = sum(r[1] for r in rows) / len(rows)
    bok = sum(r[2] for r in rows if r[1]) / max(1, sum(r[1] for r in rows))
    heads = sorted({r[3] for r in rows if r[3] is not None})
    cause = []
    if emp > 0.5:
        cause.append(f"UNDERRUN (queue empty {emp:.0%}; bridge allowed {bok:.0%} of that)")
    for h in heads:
        if h is None: continue
        if h < 0:
            cause.append("bridge audio playing (soft part counted as silence?)")
        else:
            p = ph.get(h, {})
            st, en = p.get("tts_start_s"), p.get("tts_end_s")
            where = "start" if st is not None and a - st < 0.6 else "end" if en is not None and en - (a + d) < 0.3 else "middle"
            cause.append(f"inside chunk {h} ({where}; {st}-{en}) '{(p.get('spoken') or '')[:50]}'")
    print(f"{a:7.2f} {d:.2f}s  " + " | ".join(cause))
