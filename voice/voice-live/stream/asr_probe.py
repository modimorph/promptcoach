#!/usr/bin/env python3
import json, subprocess, sys, threading, time
raw, kind, out = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent.parent / "live"))
from stream import asr_cmd
p = subprocess.Popen(asr_cmd(kind), stdin=subprocess.PIPE, stdout=subprocess.PIPE)
lines = []
ready = threading.Event()
def rd():
    for l in p.stdout:
        d = json.loads(l); d["t"] = time.time(); lines.append(d)
        if d.get("ready"): ready.set()
threading.Thread(target=rd, daemon=True).start()
ready.wait(180)
data = open(raw, "rb").read()
blk = 640
t0 = time.time() + 0.05
for i in range(0, len(data), blk):
    d = t0 + (i // 2) / 16000 - time.time()
    if d > 0: time.sleep(d)
    p.stdin.write(data[i:i + blk]); p.stdin.flush()
p.stdin.close(); p.wait(60)
with open(out, "w") as f:
    f.write(json.dumps({"t0": t0}) + "\n")
    for d in lines: f.write(json.dumps(d) + "\n")
fin = [d for d in lines if d.get("final")]
print("results", len(lines), "finals", len(fin))
print(" ".join(d["text"] for d in fin))
