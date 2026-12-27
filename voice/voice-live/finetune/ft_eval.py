import glob,os,json,numpy as np,torch,torchaudio,soundfile as sf
from speechbrain.inference.speaker import EncoderClassifier
from voxcpm import VoxCPM
c=EncoderClassifier.from_hparams(source="speechbrain/spkrec-ecapa-voxceleb",savedir=os.path.expanduser("~/.cache/sb_ecapa"),run_opts={"device":"cpu"})
def emb(a,sr): return torch.nn.functional.normalize(c.encode_batch(torchaudio.functional.resample(torch.tensor(a),sr,16000)[None]).squeeze(),dim=0)
def embf(p): x,sr=sf.read(p,dtype="float32"); return emb(x if x.ndim==1 else x.mean(1),sr)
Z="/mnt/c/cluster/zref/"; val=[json.loads(l)["audio"] for l in open("/mnt/c/cluster/ft/data/val.jsonl")]
TG={"val_new_mic":[embf(p) for p in val],"heldout_dictation":[embf(Z+"u-3e31361b-bfc6-44ab-bee2-97067929da9c.wav"),embf(Z+"u-9e10d50b-31ed-416d-b37a-ec10c704d270.wav")]}
texts=json.load(open("/mnt/c/cluster/newtts_texts.json")); ref=glob.glob("/mnt/c/cluster/ft/data/clips/b01_*.wav")[0]
res={}
for name,lp in [("base",None)]+[(os.path.basename(d),d) for d in sorted(glob.glob("/mnt/c/cluster/ft/ckpt/lora/step_*"))]:
    m=VoxCPM.from_pretrained("openbmb/VoxCPM2",load_denoiser=False,lora_weights_path=lp) if lp else VoxCPM.from_pretrained("openbmb/VoxCPM2",load_denoiser=False)
    sr=m.tts_model.sample_rate; s={k:[] for k in TG}
    for k,t in texts.items():
        w=m.generate(text=t,reference_wav_path=ref,cfg_value=2.0,inference_timesteps=10) if not lp else m.generate(text=t,cfg_value=2.0,inference_timesteps=10)
        sf.write(f"/mnt/c/cluster/t1_out/ft_{name}_{k}.wav",w,sr); e=emb(w,sr)
        for g,v in TG.items(): s[g].append(float(np.mean([e@h for h in v])))
    res[name]={g:round(float(np.mean(v)),3) for g,v in s.items()}; print(name,res[name],flush=True); del m; torch.cuda.empty_cache()
json.dump(res,open("/mnt/c/cluster/ft/ft_scores.json","w"),indent=1)
