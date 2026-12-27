import subprocess,json,sys,os,re
SEND=os.environ.get("TG_SEND_PY") or "bin/tg_send.py"
LOG=os.environ.get("TG_SENT_LOG") or os.path.expanduser("~/cluster/voice-live/samples/telegram_sent.json")
def rec(mid):
    d=json.load(open(LOG)); d.setdefault("sent_message_ids",[]).append(mid); json.dump(d,open(LOG,"w"))
def send(item,caption=None):
    shortcut=os.path.isfile(item) and item.lower().endswith(".shortcut")
    a=[sys.executable,SEND,"--purpose","deliverable"]
    if shortcut: a+=["--as-file"]
    if caption is not None: a+=["--caption",caption]
    r=subprocess.run(a+["--",item],capture_output=True,text=True)
    mids=re.findall(r"^OK .* msg=(\d+)\s*$",r.stdout,re.M)
    if r.returncode or not mids: print("TG ERR",(r.stdout+r.stderr).strip()[-300:]); return None
    return int(mids[-1])
def text(t):
    m=send(t)
    if m: rec(m); print("text",m)
def audio(p,cap):
    m=send(p,cap)
    if m: rec(m); print("audio",os.path.basename(p),m)
