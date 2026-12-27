from __future__ import annotations

import argparse
import html
import json
import random
import sys
from pathlib import Path

from . import gate as GT
from .harvest import read_jsonl, write_jsonl

VOTE = {"y": 1.0, "x": 0.0, "same": 0.5}


def build_sheet(pairs: list[dict], out: Path, sheet_id: str, seed: int = 7, title: str = "Which rewrite would you send?") -> Path:
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    rng = random.Random(f"{sheet_id}-{seed}")
    pairs = list(pairs)
    rng.shuffle(pairs)
    items, keys, shown = [], [], []
    for i, p in enumerate(pairs, 1):
        item = f"{sheet_id}-{i:02d}"
        a = rng.choice(["x", "y"])
        b = "y" if a == "x" else "x"
        items.append({"item": item, **{k: p.get(k) for k in ("key", "stratum", "input", "x", "y", "src_x", "src_y", "expect")}})
        keys.append({"item": item, "a": a})
        shown.append({"item": item, "input": p["input"], "A": p[a], "B": p[b]})
    write_jsonl(out / "items.jsonl", items)
    write_jsonl(out / "key.jsonl", keys)
    (out / "sheet.html").write_text(render_html(sheet_id, title, shown))
    return out / "sheet.html"


def period_pairs(golden_out: list[dict], n: int = 30, seed: int = 7) -> list[dict]:
    diff = [it for it in golden_out if it["kind"] == "rewrite" and it["champ_out"].strip() != it["chall_out"].strip()]
    rng = random.Random(seed)
    pick = rng.sample(diff, min(n, len(diff)))
    return [{"key": it["gid"], "input": it["input"], "x": it["champ_out"], "y": it["chall_out"], "stratum": "period",
             "src_x": "champion", "src_y": "challenger"} for it in pick]


def import_export(export: Path, sheet: Path) -> dict:
    exp = json.loads(Path(export).read_text())
    sheet = Path(sheet)
    items = {r["item"]: r for r in read_jsonl(sheet / "items.jsonl")}
    shown_a = {r["item"]: r["a"] for r in read_jsonl(sheet / "key.jsonl")}
    rows, att = [], []
    for item, ch in exp["labels"].items():
        if item not in items or ch not in ("A", "B", "same"):
            continue
        a = shown_a[item]
        human = "same" if ch == "same" else a if ch == "A" else ("y" if a == "x" else "x")
        r = {**items[item], "human": human}
        if r.get("expect"):
            att.append(human == r["expect"])
        rows.append(r)
    write_jsonl(sheet / "labels.jsonl", rows)
    return {"labels": len(rows), "of": len(items), "attention_ok": f"{sum(att)}/{len(att)}" if att else "-",
            "same": sum(r["human"] == "same" for r in rows)}


def load_all(root: Path) -> list[dict]:
    return [r for p in sorted(Path(root).glob("*/labels.jsonl")) for r in read_jsonl(p)]


def period_votes(root: Path, period: str) -> dict:
    p = Path(root) / period / "labels.jsonl"
    return {r["key"]: VOTE[r["human"]] for r in read_jsonl(p) if r.get("stratum") == "period"} if p.exists() else {}


def calibrate(rows: list[dict], judges: dict) -> dict:
    from .evidence import agreement
    out = {}
    for name, j in judges.items():
        jv = [GT.swapped_judge(r["input"], r["x"], r["y"], j["fn"]) for r in rows]
        hv = [VOTE[r["human"]] for r in rows]
        a, n = agreement(jv, hv)
        per = [(x, h) for x, h, r in zip(jv, hv, rows) if r.get("stratum") == "period"]
        ap, npd = agreement([x for x, _ in per], [h for _, h in per])
        out[name] = {"n": n, "agree": a, "n_period": npd, "agree_period": ap, "family": j["family"]}
    return out


def render_html(sheet_id: str, title: str, shown: list[dict]) -> str:
    data = json.dumps(shown, ensure_ascii=False).replace("</", "<\\/")
    return PAGE.replace("__TITLE__", html.escape(title)).replace("__ID__", html.escape(sheet_id)).replace("__DATA__", data)


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Rewrite A/B Sheet</title>
<style>
:root{--bg:#faf9f6;--fg:#1f1e1c;--muted:#6b6862;--card:#fff;--line:#e3e0d8;--hi:#fde68a;--acc:#2f5d50;--btn:#efece4}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#171716;--fg:#ecebe7;--muted:#a19e97;--card:#222220;--line:#363532;--hi:#6b5410;--acc:#7fc3ae;--btn:#2c2b29}}
:root[data-theme="dark"]{--bg:#171716;--fg:#ecebe7;--muted:#a19e97;--card:#222220;--line:#363532;--hi:#6b5410;--acc:#7fc3ae;--btn:#2c2b29}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 -apple-system,system-ui,sans-serif}
main{max-width:1000px;margin:0 auto;padding:20px 16px 40px}
h1{font-size:18px;margin:0 0 4px}.sub{color:var(--muted);font-size:14px;margin-bottom:16px}
.bar{height:6px;background:var(--line);border-radius:3px;overflow:hidden;margin-bottom:16px}.bar>div{height:100%;background:var(--acc)}
.orig{background:var(--btn);border-radius:8px;padding:12px 14px;margin-bottom:14px;white-space:pre-wrap;word-break:break-word}
.lab{font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);margin-bottom:4px}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:12px}@media(max-width:700px){.pair{grid-template-columns:1fr}}
.card{background:var(--card);border:2px solid var(--line);border-radius:10px;padding:12px 14px;cursor:pointer;white-space:pre-wrap;word-break:break-word}
.card:hover{border-color:var(--acc)}.card.sel{border-color:var(--acc);box-shadow:0 0 0 2px var(--acc) inset}
mark{background:var(--hi);color:inherit;border-radius:2px}
.row{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px}
button{font:inherit;padding:8px 14px;border-radius:8px;border:1px solid var(--line);background:var(--btn);color:var(--fg);cursor:pointer}
button.primary{background:var(--acc);color:var(--bg);border-color:var(--acc)}
kbd{font-size:12px;border:1px solid var(--line);border-radius:4px;padding:0 4px;margin-left:4px;color:var(--muted)}
#done{display:none}pre{white-space:pre-wrap;word-break:break-all;font-size:12px;background:var(--btn);padding:8px;border-radius:6px}
</style></head><body><main>
<h1>__TITLE__</h1>
<div class="sub">Sheet __ID__. Pick the rewrite you would rather send to your coding agent. Highlights show where A and B differ. Your choices stay on this computer.</div>
<div class="bar"><div id="prog" style="width:0"></div></div>
<section id="q">
<div class="lab">Original <span id="n"></span></div><div class="orig" id="orig"></div>
<div class="pair"><div><div class="lab">A</div><div class="card" id="A"></div></div><div><div class="lab">B</div><div class="card" id="B"></div></div></div>
<div class="row"><button data-c="A">A is better<kbd>A</kbd></button><button data-c="same">Same / can't tell<kbd>S</kbd></button><button data-c="B">B is better<kbd>B</kbd></button><button id="back">Back<kbd>&#9003;</kbd></button></div>
</section>
<section id="done"><h1>Done: <span id="cnt"></span> labelled</h1>
<div class="sub">Download the file, then run the import command below on the Mac.</div>
<div class="row"><button class="primary" id="dl">Download labels</button><button id="cp">Copy JSON</button><button id="again">Review again</button></div>
<pre id="cmd"></pre></section>
</main><script>
const ID="__ID__",D=__DATA__,K="abs-"+ID;let L={},i=0;
try{const s=JSON.parse(localStorage.getItem(K)||"null");if(s){L=s.L||{};i=Math.min(s.i||0,D.length)}}catch(e){}
function save(){try{localStorage.setItem(K,JSON.stringify({L,i}))}catch(e){}}
function esc(s){return s.replace(/[&<>]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;"}[c]))}
function diff(a,b){const x=a.split(/(\s+)/),y=b.split(/(\s+)/),n=x.length,m=y.length,T=[];for(let p=0;p<=n;p++)T.push(new Int32Array(m+1));
for(let p=n-1;p>=0;p--)for(let q=m-1;q>=0;q--)T[p][q]=x[p]===y[q]?T[p+1][q+1]+1:Math.max(T[p+1][q],T[p][q+1]);
let p=0,q=0,ka=new Set(),kb=new Set();while(p<n&&q<m){if(x[p]===y[q]){ka.add(p);kb.add(q);p++;q++}else if(T[p+1][q]>=T[p][q+1])p++;else q++}
const f=(w,k)=>w.map((t,j)=>k.has(j)||!t.trim()?esc(t):"<mark>"+esc(t)+"</mark>").join("");return [f(x,ka),f(y,kb)]}
function show(){if(i>=D.length){fin();return}document.getElementById("q").style.display="";document.getElementById("done").style.display="none";
const d=D[i],h=diff(d.A,d.B);document.getElementById("orig").textContent=d.input;document.getElementById("A").innerHTML=h[0];document.getElementById("B").innerHTML=h[1];
document.getElementById("n").textContent="("+(i+1)+" of "+D.length+")";document.getElementById("prog").style.width=(100*i/D.length)+"%";
["A","B"].forEach(s=>document.getElementById(s).classList.toggle("sel",L[d.item]===s))}
function pick(c){L[D[i].item]=c;i++;save();show()}
function out(){return JSON.stringify({sheet:ID,ts:new Date().toISOString(),labels:L})}
function fin(){document.getElementById("q").style.display="none";document.getElementById("done").style.display="";document.getElementById("prog").style.width="100%";
document.getElementById("cnt").textContent=Object.keys(L).length+" of "+D.length;
document.getElementById("cmd").textContent="cd ~/cluster/prompt-coach/lab && ../.venv/bin/python -m coachlab.labels import ~/Downloads/"+ID+"-labels.json --sheet ../data/labels/"+ID}
document.querySelectorAll("button[data-c]").forEach(b=>b.onclick=()=>pick(b.dataset.c));
document.getElementById("A").onclick=()=>pick("A");document.getElementById("B").onclick=()=>pick("B");
document.getElementById("back").onclick=()=>{if(i>0){i--;save();show()}};
document.getElementById("again").onclick=()=>{i=0;save();show()};
document.getElementById("dl").onclick=()=>{const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([out()],{type:"application/json"}));a.download=ID+"-labels.json";a.click()};
document.getElementById("cp").onclick=()=>{try{navigator.clipboard.writeText(out())}catch(e){}};
document.addEventListener("keydown",e=>{if(i>=D.length||e.metaKey||e.ctrlKey)return;const k=e.key.toLowerCase();
if(k==="a"||k==="1")pick("A");else if(k==="b"||k==="2")pick("B");else if(k==="s"||k==="3")pick("same");else if(e.key==="Backspace"&&i>0){e.preventDefault();i--;save();show()}});
show();
</script></body></html>
"""


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("seed"); s.add_argument("--pairs", required=True); s.add_argument("--out", required=True); s.add_argument("--id", required=True)
    p = sub.add_parser("period"); p.add_argument("--eval", required=True); p.add_argument("--out", required=True); p.add_argument("--id", required=True); p.add_argument("--n", type=int, default=30)
    i = sub.add_parser("import"); i.add_argument("export"); i.add_argument("--sheet", required=True)
    t = sub.add_parser("status"); t.add_argument("--root", default=str(Path(__file__).resolve().parents[2] / "data" / "labels"))
    a = ap.parse_args(argv)
    if a.cmd == "seed":
        print(build_sheet(read_jsonl(Path(a.pairs)), Path(a.out), a.id))
    elif a.cmd == "period":
        ev = json.loads(Path(a.eval).read_text())
        print(build_sheet(period_pairs(ev["golden"], a.n), Path(a.out), a.id))
    elif a.cmd == "import":
        print(json.dumps(import_export(Path(a.export), Path(a.sheet))))
    else:
        for d in sorted(Path(a.root).glob("*/items.jsonl")):
            lab = d.parent / "labels.jsonl"
            print(d.parent.name, "items", sum(1 for _ in open(d)), "labelled", sum(1 for _ in open(lab)) if lab.exists() else 0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
