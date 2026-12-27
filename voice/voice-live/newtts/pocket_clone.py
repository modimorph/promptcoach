import os,sys,time,json,torch,soundfile as sf
from pocket_tts import TTSModel
V="/Users/user/cluster/voice-live/"; S=V+"samples/"
texts=json.load(open(V+"newtts/texts.json"))
t0=time.perf_counter(); m=TTSModel.load_model(); print("load s",round(time.perf_counter()-t0,1),"has_clone",m.has_voice_cloning,flush=True)
res={}
for ref in ("short","long"):
    t0=time.perf_counter(); st=m.get_state_for_audio_prompt(V+f"voice/owner_ref_dictation_{ref}.wav"); enc=time.perf_counter()-t0
    print(ref,"encode s",round(enc,2),flush=True)
    for k,t in texts.items():
        if ref=="short" and k=="a":
            list(m.generate_audio_stream(st,"Warm up."))
        t0=time.perf_counter(); ch=[]; fa=None
        for i,c in enumerate(m.generate_audio_stream(st,t)):
            if i==0: fa=1000*(time.perf_counter()-t0)
            ch.append(c)
        dt=time.perf_counter()-t0; a=torch.cat(ch).squeeze().numpy(); d=len(a)/m.sample_rate
        sf.write(S+f"pocketclone_owner_{ref}_{k}.wav",a,m.sample_rate)
        res[f"{ref}_{k}"]=dict(first_ms=round(fa),gen_s=round(dt,2),audio_s=round(d,2),rtf=round(dt/d,3),encode_s=round(enc,2)); print(ref,k,res[f"{ref}_{k}"],flush=True)
json.dump(res,open(V+"newtts/pocket_res.json","w"),indent=1)
