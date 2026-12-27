#!/usr/bin/env python3
import json, sys, time, pathlib, http.client, urllib.parse, re
HOME = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "live"))
from stream import STREAM_PROMPT, pick_rewriter, drop_overlap
import guard
run = pathlib.Path(sys.argv[1]); pf = sys.argv[2]
url_choice = sys.argv[sys.argv.index("--url") + 1] if "--url" in sys.argv else "auto"
ratio = float(sys.argv[sys.argv.index("--ratio") + 1]) if "--ratio" in sys.argv else 1.2
prompt = STREAM_PROMPT if pf == "builtin" else open(pf).read().strip()
judge_src = open(HOME / "stream/score.py").read()
JUDGE = judge_src[judge_src.index('JUDGE = """') + 11:judge_src.index('"""', judge_src.index('JUDGE = """') + 11)]
url, model = pick_rewriter(url_choice, "http://100.100.0.10:8085/v1")
ju, jm = pick_rewriter("pc", "http://100.100.0.10:8085/v1")
def call(u, model, sysm, user, mt, temp=0.1, to=10):
    u = urllib.parse.urlsplit(u)
    c = http.client.HTTPConnection(u.hostname, u.port, timeout=to)
    body = {"model": model, "temperature": temp, "max_tokens": mt, "stream": False, "chat_template_kwargs": {"enable_thinking": False},
            "messages": [{"role": "system", "content": sysm}, {"role": "user", "content": user}]}
    t = time.perf_counter(); c.request("POST", u.path + "/chat/completions", json.dumps(body), {"Content-Type": "application/json"})
    j = json.loads(c.getresponse().read()); return j["choices"][0]["message"]["content"].strip(), (time.perf_counter() - t) * 1e3
tj = json.loads((run / "transcript.json").read_text())
srcs = [p["raw"] for p in tj["phrases"] if p.get("raw")]
if "--sentences" in sys.argv:
    merged, cur = [], []
    for r in srcs:
        cur.append(r)
        if r.rstrip()[-1:] in ".?!":
            merged.append(" ".join(cur)); cur = []
    if cur: merged.append(" ".join(cur))
    srcs = merged
FILL = {"um", "uh", "ah", "hmm"}
src_hist, out_hist, rows = [], [], []
for raw in srcs:
    clean = " ".join(("uh," if re.sub(r"\W", "", w.lower()) == "ah" else w) for w in raw.split())
    user = f"Source so far: {' '.join(src_hist)[-300:] or '(start)'}\nYour interpretation so far: {' '.join(out_hist)[-300:] or '(start)'}\nNEW source clause: {clean}"
    try:
        out, ms = call(url, model, prompt, user, int(len(clean.split()) * 2 * ratio) + 12)
        out = drop_overlap(" ".join(out_hist[-2:]), out.split("\n")[0].strip().strip('"'))
    except Exception as e:
        out, ms = None, -1
    ok, why = (guard.check(clean, out, dict(len_min=0.4, len_max=ratio + 0.3, new_abs=99, new_frac=1.0, edit_max=1.0)) if out else (False, "none"))
    spoken = out if ok else clean
    src_hist.append(clean); out_hist.append(spoken)
    g = None
    src_nf = " ".join(w for w in clean.split() if re.sub(r"\W", "", w.lower()) not in FILL)
    if len(src_nf.split()) >= 3:
        try:
            t, _ = call(ju, jm, JUDGE, f"SOURCE: {src_nf}\nOUTPUT: {spoken}", 60, 0, 20); g = json.loads(t[t.index("{"):t.rindex("}") + 1])
        except Exception:
            g = None
    rows.append({"src": clean, "out": out, "ok": ok, "why": why, "ms": round(ms), "g": g})
    print(f"{round(ms):5d} {('OK' if ok else why)[:14]:14s} | {clean} => {out} | {g}", flush=True)
gr = [r for r in rows if r["g"]]
c1 = [r for r in gr if str(r["g"].get("level")).upper() in ("C1", "C2") and r["g"].get("upgraded") and r["g"].get("meaning_kept") and not r["g"].get("invented")]
up = [r for r in gr if r["g"].get("upgraded") and r["g"].get("meaning_kept") and not r["g"].get("invented")]
b2 = [r for r in gr if str(r["g"].get("level")).upper() in ("B2", "C1", "C2") and r["g"].get("upgraded") and r["g"].get("meaning_kept") and not r["g"].get("invented")]
bad = [r for r in gr if r["ok"] and (not r["g"].get("meaning_kept") or r["g"].get("invented"))]
ms = sorted(r["ms"] for r in rows if r["ms"] > 0)
nin = sum(len(r["src"].split()) for r in rows); nout = sum(len((r["out"] if r["ok"] else r["src"]).split()) for r in rows)
print(json.dumps({"prompt": pf, "url": url, "c1_rate": round(len(c1) / max(1, len(gr)), 2), "upgraded_rate": round(len(up) / max(1, len(gr)), 2), "b2up_rate": round(len(b2) / max(1, len(gr)), 2),
                  "meaning_bad": len(bad), "guard_fail": sum(1 for r in rows if not r["ok"]), "n": len(rows),
                  "ms_p50": ms[len(ms) // 2] if ms else None, "len_ratio": round(nout / max(1, nin), 2)}))
