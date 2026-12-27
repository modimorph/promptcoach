#!/usr/bin/env python3
import sys,os,json,subprocess,re,wave,struct
def ff(a): return subprocess.run(["ffmpeg","-hide_banner","-nostats","-y"]+a,capture_output=True,text=True)
def measure(p):
    r=ff(["-i",p,"-af","highpass=f=70,loudnorm=I=-23:TP=-2:LRA=7:print_format=json","-f","null","-"]).stderr
    return json.loads(r[r.rindex("{"):r.rindex("}")+1])
def norm(src,dst):
    m=measure(src)
    af=("highpass=f=70,loudnorm=I=-23:TP=-2:LRA=7:measured_I=%s:measured_LRA=%s:measured_TP=%s:measured_thresh=%s:offset=%s:linear=true"
        %(m["input_i"],m["input_lra"],m["input_tp"],m["input_thresh"],m["target_offset"]))
    r=ff(["-i",src,"-af",af,"-ar","48000","-ac","1","-c:a","pcm_s16le",dst])
    if r.returncode: raise SystemExit(r.stderr[-400:])
    return m
out,prefix,blocks=sys.argv[1],sys.argv[2],sys.argv[3:]
nd=[];stats=[]
for i,b in enumerate(blocks):
    d=os.path.join(out,f"{prefix}_norm_{i+1:02d}.wav"); m=norm(b,d); nd.append(d)
    stats.append(dict(block=i+1,in_lufs=float(m["input_i"]),in_tp=float(m["input_tp"]),in_lra=float(m["input_lra"])))
lst=os.path.join(out,f"{prefix}.concat.txt")
sil=os.path.join(out,"sil.wav"); ff(["-f","lavfi","-i","anullsrc=r=48000:cl=mono","-t","0.4","-c:a","pcm_s16le",sil])
open(lst,"w").write("".join(f"file '{p}'\nfile '{sil}'\n" for p in nd))
final=os.path.join(out,f"{prefix}.wav"); r=ff(["-f","concat","-safe","0","-i",lst,"-c:a","pcm_s16le",final])
if r.returncode: raise SystemExit(r.stderr[-400:])
dur=float(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",final]))
print(json.dumps(dict(final=final,seconds=round(dur,1),blocks=stats),indent=1))
json.dump(dict(final=final,seconds=dur,blocks=stats),open(os.path.join(out,f"{prefix}.levels.json"),"w"))
