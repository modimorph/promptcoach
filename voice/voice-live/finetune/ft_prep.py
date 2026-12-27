#!/usr/bin/env python3
import sys,os,json,glob,random,numpy as np,soundfile as sf
src,out=os.path.abspath(sys.argv[1]),os.path.abspath(sys.argv[2]); nval=int(sys.argv[sys.argv.index("--val-blocks")+1]) if "--val-blocks" in sys.argv else 1
os.makedirs(out+"/clips",exist_ok=True)
from faster_whisper import WhisperModel
m=WhisperModel("deepdml/faster-whisper-large-v3-turbo-ct2",device="cuda",compute_type="float16")
blocks=sorted(glob.glob(src+"/owner_10min_norm_*.wav")); rows={"train":[],"val":[]}
for bi,p in enumerate(blocks):
    x,sr=sf.read(p,dtype="float32"); split="val" if bi>=len(blocks)-nval else "train"
    segs,_=m.transcribe(x if sr==16000 else __import__("torchaudio").functional.resample(__import__("torch").tensor(x),sr,16000).numpy(),language="en",vad_filter=False)
    segs=[(s.start,s.end,s.text.strip()) for s in segs]; cur=None; merged=[]
    for s,e,t in segs:
        if cur and (e-cur[0]>20 or (cur[1]-cur[0]>=3 and cur[2].rstrip()[-1:] in ".?!")): merged.append(cur); cur=None
        cur=(cur[0],e,cur[2]+" "+t) if cur else (s,e,t)
    if cur: merged.append(cur)
    for k,(s,e,t) in enumerate(merged):
        if e-s<2.5 or not t: continue
        a=x[max(0,int((s-0.1)*sr)):int((e+0.15)*sr)]; f=f"{out}/clips/b{bi+1:02d}_{k:02d}.wav"; a=__import__("torchaudio").functional.resample(__import__("torch").tensor(a),sr,16000).numpy(); sf.write(f,a,16000,subtype="PCM_16")
        rows[split].append(dict(audio=f,text=t,duration=round(len(a)/16000,2)))
random.seed(7)
for sp in rows:
    for r in rows[sp]:
        if sp=="train" and random.random()<0.4: r["ref_audio"]=random.choice([q["audio"] for q in rows[sp] if q["audio"]!=r["audio"]])
    open(f"{out}/{sp}.jsonl","w").write("".join(json.dumps(r)+"\n" for r in rows[sp]))
    print(sp,len(rows[sp]),"clips",round(sum(r["duration"] for r in rows[sp]),1),"s")
