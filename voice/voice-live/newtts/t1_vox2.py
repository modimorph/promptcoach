import os,sys,time,json,torch,soundfile as sf
T="/mnt/c/cluster/zref/t1/"; OUT="/mnt/c/cluster/t1_out/"
texts=json.load(open("/mnt/c/cluster/newtts_texts.json"))
dt=open(T+"d_ref.txt").read().strip(); ot=open("/mnt/c/cluster/zref/owner_ref_dictation_long.txt").read().strip()
refs=[("div_raw",T+"d_ref_raw.wav",dt),("div_norm",T+"d_ref_norm.wav",dt),("div_afftdn",T+"d_ref_afftdn.wav",dt),("oldlong_norm",T+"ref_oldlong_norm.wav",ot),("oldlong_raw","/mnt/c/cluster/zref/owner_ref_dictation_long.wav",ot)]
from voxcpm import VoxCPM
m=VoxCPM.from_pretrained("openbmb/VoxCPM2",load_denoiser=False); osr=m.tts_model.sample_rate
for var,ref,pt in refs:
    for k,t in texts.items():
        w=m.generate(text=t,prompt_wav_path=ref,prompt_text=pt,reference_wav_path=ref,cfg_value=2.0,inference_timesteps=10,retry_badcase=True)
        sf.write(OUT+f"vox_{var}_{k}.wav",w,osr); print(var,k,flush=True)
print("DONE")
