import glob, json, os, re, sys, pathlib
HOME = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HOME / "live"))
import stream as S

SIRI = {"17-46-04", "17-46-44", "18-45-25", "19-03-11", "19-04-05"}
SCREEN = ["So how do you feel that we are moving in terms of the how speed going?",
          "Hey, Alex, I have a question.", "so demolishing.", "but We're gonna um fixing it, but it's",
          "that we are using the right uh method", "I don not where would you put"]


def clean(raw, prev_tail=(), start=True):
    w = S.asr_cleanup(raw).split()
    return S.tidy(S.strip_fillers(w, prev_tail), start)


items, seen = [], set()
for d in sorted(glob.glob(str(HOME / "sessions/2026-*"))):
    sid = d[-8:]
    rl = os.path.join(d, "run.log")
    if sid in SIRI or not os.path.exists(rl):
        continue
    m = re.search(r"log=(\S+chunks-\S+\.jsonl)", open(rl).read())
    if not m or not os.path.exists(m.group(1)):
        continue
    chunks = [json.loads(l) for l in open(m.group(1)) if l.strip()]
    chunks = [c for c in chunks if c.get("raw")]
    src_hist, buf = [], []
    for c in chunks:
        raw = c["raw"]
        c_clean = clean(raw)
        n = len([x for x in c_clean.split() if S.NORM(x) not in S.FILL])
        if n >= 2 and raw.lower() not in seen:
            seen.add(raw.lower())
            items.append(dict(id=f"{sid}-c{c['id']}", kind="chunk", session=sid, raw=raw, src=c_clean,
                              prev=" ".join(src_hist)[-300:], screenshot=raw in SCREEN,
                              old_out=c.get("rewrite") or "", old_fallback=c.get("fallback", "")))
        src_hist.append(c_clean)
        buf.append(raw)
        if raw.rstrip()[-1:] in ".?!" and len(buf) > 1:
            j = " ".join(buf)
            jc = clean(j)
            if len(jc.split()) >= 5 and j.lower() not in seen:
                seen.add(j.lower())
                items.append(dict(id=f"{sid}-s{c['id']}", kind="sentence", session=sid, raw=j, src=jc, prev="",
                                  screenshot=False, old_out="", old_fallback=""))
        if raw.rstrip()[-1:] in ".?!":
            buf = []
for s in SCREEN:
    assert any(it["raw"] == s for it in items), s
out = HOME / "stream/rw_evalset.jsonl"
with open(out, "w") as f:
    for it in items:
        f.write(json.dumps(it) + "\n")
print(len(items), "items;", sum(i["kind"] == "chunk" for i in items), "chunks,", sum(i["kind"] == "sentence" for i in items), "sentences ->", out)
