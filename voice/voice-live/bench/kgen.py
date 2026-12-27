import torch,time,json,os,soundfile as sf,numpy as np
from moshi.models.loaders import CheckpointInfo
from moshi.models.tts import TTSModel
texts={"a":"Hi everyone, thanks for joining today. I'd like to walk you through what we shipped this week, where we're blocked, and what I need from the team before Friday.",
"b":"Quick update on the rewrite tool: it now runs in Chrome and in the terminal, and the nightly training starts at seven. I'll share the first results on Monday.",
"c":"I see your point, but I'd rather test both options first. Let's run them side by side tomorrow and decide based on the numbers."}
refs={"short":"/mnt/c/cluster/zref/owner_ref_dictation_short.wav","long":"/mnt/c/cluster/zref/owner_ref_dictation_long.wav"}
out="/mnt/c/cluster/owner_out/kyutai";os.makedirs(out,exist_ok=True)
ci=CheckpointInfo.from_hf_repo('kyutai/tts-0.75b-en-public')
t0=time.time();m=TTSModel.from_checkpoint_info(ci,n_q=16,temp=0.6,cfg_coef=3,device=torch.device("cuda"));print("load",time.time()-t0,flush=True)
sr=m.mimi.sample_rate;res=[]
def run(text,prefix):
    entries=m.prepare_script([text],padding_between=1)
    skip=int(sr*prefix.shape[-1]/m.mimi.frame_rate)
    pcms=[];st={"n":0,"first":None};t=time.time()
    def on(frame):
        if (frame[:,1:]!=-1).all():
            p=m.mimi.decode(frame[:,1:,:]).cpu().clip(-1,1);pcms.append(p);st["n"]+=p.shape[-1]
            if st["first"] is None and st["n"]>skip: st["first"]=time.time()-t
    with m.mimi.streaming(1): m.generate([entries],[],on_frame=on,prefixes=[prefix])
    torch.cuda.synchronize();dt=time.time()-t
    a=torch.cat(pcms,-1)[0,0][skip:].numpy();return a,dt,st["first"]
for rn,rp in refs.items():
    tp=time.time();prefix=m.get_prefix(rp);torch.cuda.synchronize();pt=time.time()-tp
    print(rn,"prefix_s",pt,"prefix_len",prefix.shape,flush=True)
    for i,(k,tx) in enumerate(texts.items()):
        if rn=="short" and k=="a":
            run("Hello there, this is a warm up sentence.",prefix)
        a,dt,fa=run(tx,prefix);dur=len(a)/sr
        f=f"{out}/{rn}_{k}.wav";sf.write(f,a,sr)
        r=dict(ref=rn,k=k,gen_s=dt,dur=dur,rtf=dt/dur,first_after_prefix_ms=fa*1000 if fa else None,prefix_ms=pt*1000,file=f);res.append(r);print(r,flush=True)
json.dump(res,open(out+"/times.json","w"))
