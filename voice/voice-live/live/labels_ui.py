import difflib
import json
import os
import pathlib
import re
import time

HOME = pathlib.Path(os.environ.get("VL_HOME", pathlib.Path.home() / "cluster/voice-live"))
KINDS = ("good", "bad", "fix_text", "fix_transcript", "voice_bad")
TEXT_KINDS = ("fix_text", "fix_transcript")
COACH = pathlib.Path(os.environ.get("VL_COACH_ROOT", pathlib.Path.home() / "cluster/prompt-coach"))
MAX_TEXT = 2000


def _dirs():
    return HOME / "sessions", HOME / "logs"


def _jl(p):
    out = []
    try:
        for ln in pathlib.Path(p).read_text().splitlines():
            try:
                if ln.strip():
                    out.append(json.loads(ln))
            except ValueError:
                pass
    except OSError:
        pass
    return out


def _norm(s):
    return re.sub(r"\W+", " ", (s or "").lower()).strip()


def resolve_tag(session):
    sess, logs = _dirs()
    d = sess / session
    cache = d / "tag.json"
    try:
        return json.loads(cache.read_text())["tag"]
    except (OSError, ValueError, KeyError):
        pass
    try:
        ph = json.loads((d / "transcript.json").read_text())["phrases"]
    except (OSError, ValueError, KeyError):
        return None
    want = {p["id"]: _norm(p.get("raw")) for p in ph if _norm(p.get("raw"))}
    if not want:
        return None
    best, best_n = None, 0
    for f in logs.glob("telemetry-*.jsonl"):
        n = sum(1 for r in _jl(f) if r.get("type") == "utt" and want.get(r.get("id")) == _norm(r.get("raw")))
        if n > best_n:
            best, best_n = f.name[len("telemetry-"):-len(".jsonl")], n
    if best and best_n * 2 >= len(want):
        try:
            cache.write_text(json.dumps({"tag": best, "matched": best_n, "of": len(want)}))
        except OSError:
            pass
        return best
    return None


def signals_path(t=None):
    return _dirs()[1] / f"signals-{time.strftime('%Y%m%d', time.localtime(t))}.jsonl"


def write_signal(session, pid, kind, text=None, now=None):
    if kind not in KINDS:
        raise ValueError("kind")
    if not re.fullmatch(r"[\w.-]+", session or ""):
        raise ValueError("session")
    pid = int(pid)
    if kind in TEXT_KINDS:
        text = (text or "").strip()[:MAX_TEXT]
        if not text:
            raise ValueError("text")
    else:
        text = None
    tag = resolve_tag(session)
    t = time.time() if now is None else now
    row = {"type": "label", "v": 1, "utt": f"{tag}-{pid}" if tag else None, "session": session, "pid": pid, "kind": kind, "t_epoch": round(t, 3)}
    safe = dict(row)
    if text:
        row["text"] = text
    p = signals_path(t)
    p.parent.mkdir(parents=True, exist_ok=True)
    new = not p.exists()
    with open(p, "a") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    if new:
        os.chmod(p, 0o600)
    return safe


def given(session=None):
    out = {}
    for f in sorted(_dirs()[1].glob("signals-*.jsonl"))[-3:]:
        for r in _jl(f):
            if r.get("type") == "label" and (session is None or r.get("session") == session):
                k = f"{r.get('session')}:{r.get('pid')}"
                if r.get("kind") not in out.setdefault(k, []):
                    out[k].append(r.get("kind"))
    return out


def _doubt(p):
    r, s = _norm(p.get("raw")), _norm(p.get("spoken"))
    ratio = 1 - difflib.SequenceMatcher(None, r, s).ratio() if r and s else 1.0
    return (0 if p.get("fallback") else 1, -ratio)


def label20(n=20, days=7, now=None):
    sess, _ = _dirs()
    done = given()
    cutoff = (time.time() if now is None else now) - days * 86400
    items = []
    for d in sorted(sess.glob("*/"), reverse=True):
        t = d / "transcript.json"
        if not t.exists() or d.stat().st_mtime < cutoff:
            continue
        try:
            ph = json.loads(t.read_text())["phrases"]
        except (OSError, ValueError, KeyError):
            continue
        for p in ph:
            if not _norm(p.get("raw")) or f"{d.name}:{p['id']}" in done:
                continue
            items.append((_doubt(p), {"session": d.name, "pid": p["id"], "raw": p.get("raw", ""), "spoken": p.get("spoken", ""),
                                      "fallback": bool(p.get("fallback")), "start_s": p.get("start_s"), "end_s": p.get("end_s")}))
    items.sort(key=lambda x: x[0])
    return [i for _, i in items[:n]]


SAFE_ID = re.compile(r"[\w.-]+")


def _ab_root():
    return COACH / "data" / "labels"


def ab_list():
    out = []
    for s in sorted(_ab_root().glob("*/sheet.html")):
        d = s.parent
        n = len(_jl(d / "items.jsonl"))
        lab = len(_jl(d / "labels.jsonl"))
        out.append({"id": d.name, "items": n, "labelled": lab})
    return sorted(out, key=lambda r: (r["labelled"] > 0, r["id"]))


_INJECT = """<div style="max-width:1000px;margin:0 auto;padding:0 16px 40px"><button id="vlsend" style="font:inherit;padding:10px 16px;border-radius:8px">Save to the lab (Mac)</button> <span id="vlmsg"></span></div>
<script>document.getElementById('vlsend').onclick=async()=>{const k='abs-'+ID;let L={};try{L=JSON.parse(localStorage.getItem(k)||'{}').L||{}}catch(e){}
const r=await fetch(location.pathname.replace(/\\/ab\\/[^/]+$/,'/api/ab_import')+location.search,{method:'POST',body:JSON.stringify({sheet:ID,labels:L})});
document.getElementById('vlmsg').textContent=r.ok?'saved '+JSON.stringify(await r.json()):'failed '+r.status}</script>"""


def ab_sheet(sheet_id):
    if not SAFE_ID.fullmatch(sheet_id or ""):
        return None
    p = _ab_root() / sheet_id / "sheet.html"
    try:
        h = p.read_text()
    except OSError:
        return None
    return h.replace("</body>", _INJECT + "</body>") if "</body>" in h else h + _INJECT


def ab_import(body):
    sid = str(body.get("sheet", ""))
    if not SAFE_ID.fullmatch(sid) or not isinstance(body.get("labels"), dict):
        raise ValueError("sheet")
    d = _ab_root() / sid
    if not (d / "items.jsonl").exists():
        raise ValueError("no such sheet")
    import sys
    import tempfile
    if str(COACH / "lab") not in sys.path:
        sys.path.insert(0, str(COACH / "lab"))
    from coachlab import labels as CL
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump({"sheet": sid, "labels": body["labels"]}, f)
    try:
        return CL.import_export(pathlib.Path(f.name), d)
    finally:
        os.unlink(f.name)


def asr_verify_cmd():
    return "coach asr-verify"
