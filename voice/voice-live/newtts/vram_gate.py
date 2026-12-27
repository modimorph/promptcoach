#!/usr/bin/env python3
import sys,subprocess,time,fcntl,os
CAP=float(os.environ.get("VRAM_CAP_GB","20"))
def mem():
    o=subprocess.check_output(["nvidia-smi","--query-gpu=memory.used,memory.total","--format=csv,noheader,nounits"]).decode().split(",")
    return float(o[0])/1024,float(o[1])/1024
a=sys.argv[1:]; need=float(a.pop(0)); settle=25
if a[0]=="--settle": a.pop(0); settle=float(a.pop(0))
assert a.pop(0)=="--"
lf=open("/mnt/c/cluster/vram_gate.lock","w")
t0=time.time()
while True:
    fcntl.flock(lf,fcntl.LOCK_EX)
    used,tot=mem()
    if tot-used>=need+1 and used+need<=CAP:
        print(f"[gate] launch need={need} used={used:.1f} free={tot-used:.1f} waited={time.time()-t0:.0f}s",flush=True)
        p=subprocess.Popen(a); time.sleep(settle); fcntl.flock(lf,fcntl.LOCK_UN); sys.exit(p.wait())
    fcntl.flock(lf,fcntl.LOCK_UN); print(f"[gate] wait need={need} used={used:.1f}",flush=True); time.sleep(10)
