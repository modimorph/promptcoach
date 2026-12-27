import os,sys,time,json,numpy as np,torch,soundfile as sf
T="/mnt/c/cluster/zref/t1/"; OUT="/mnt/c/cluster/t1_out/"; os.makedirs(OUT,exist_ok=True)
texts=json.load(open("/mnt/c/cluster/newtts_texts.json"))
sel=json.load(open(T+"selected.json")); txt=[r["text"] for r in sel]
x,sr=sf.read(T+"ref_norm.wav",dtype="float32")
n2=int(sum(((r["e"]-r["s"]+0.17)+0.25) for r in sel[:2])*sr); sf.write(T+"ref_norm24.wav",x[:n2],sr,subtype="PCM_16")
refs=[("raw",T+"ref_raw.wav"," ".join(txt)),("norm",T+"ref_norm.wav"," ".join(txt)),("afftdn",T+"ref_afftdn.wav"," ".join(txt)),("norm24",T+"ref_norm24.wav"," ".join(txt[:2]))]
from voxcpm import VoxCPM
m=VoxCPM.from_pretrained("openbmb/VoxCPM2",load_denoiser=False); osr=m.tts_model.sample_rate; res={}
m.generate(text="Warm up.",reference_wav_path=T+"ref_norm24.wav")
for var,ref,pt in refs:
    for k,t in texts.items():
        t0=time.time()
        w=m.generate(text=t,prompt_wav_path=ref,prompt_text=pt,reference_wav_path=ref,cfg_value=2.0,inference_timesteps=10,retry_badcase=True)
        torch.cuda.synchronize(); dt=time.time()-t0; sf.write(OUT+f"vox_{var}_{k}.wav",w,osr); res[f"{var}_{k}"]=round(dt/(len(w)/osr),3); print(var,k,res[f"{var}_{k}"],flush=True)
for k,t in texts.items():
    w=m.generate(text=t,reference_wav_path=T+"ref_norm24.wav",cfg_value=2.0,inference_timesteps=10); sf.write(OUT+f"vox_ctrl24_{k}.wav",w,osr)
json.dump(res,open(OUT+"vox_rtf.json","w")); print("DONE",flush=True)
