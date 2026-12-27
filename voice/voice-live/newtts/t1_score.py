import glob,os,sys,json,numpy as np,torch,torchaudio,soundfile as sf
from speechbrain.inference.speaker import EncoderClassifier
c=EncoderClassifier.from_hparams(source="speechbrain/spkrec-ecapa-voxceleb",savedir=os.path.expanduser("~/.cache/sb_ecapa"),run_opts={"device":"cpu"})
def emb(p):
    x,sr=sf.read(p,dtype="float32"); x=x if x.ndim==1 else x.mean(1)
    return torch.nn.functional.normalize(c.encode_batch(torchaudio.functional.resample(torch.tensor(x),sr,16000)[None]).squeeze(),dim=0)
Z="/mnt/c/cluster/zref/"; O="/mnt/c/cluster/t1_out/"
HO=[emb(Z+"u-3e31361b-bfc6-44ab-bee2-97067929da9c.wav"),emb(Z+"u-9e10d50b-31ed-416d-b37a-ec10c704d270.wav")]
print("ceiling: held-out clip vs the other held-out clip",round(float(HO[0]@HO[1]),3))
for n in ["014401DE-CEED-4C46-AFDD-70D179FF2267","38D6277E-1A4F-4BA9-B37B-45C741AFB844","756F8F85-2836-4DDF-A590-C33DD3D6BAD8","FC9472A8-1335-459E-8855-D7F1E210A291"]:
    e=emb(Z+n+".wav"); print("real training clip",n[:6],"vs held-out mean",round(float(np.mean([e@h for h in HO])),3))
G={"OLD pocket short-ref":"/mnt/c/cluster/newtts_out/pocketclone_owner_short_?.wav","OLD pocket long-ref (voice.conf)":"/mnt/c/cluster/newtts_out/pocketclone_owner_long_?.wav",
   "OLD voxcpm2 short-ref":"/mnt/c/cluster/owner_out/short_myvoice_voxcpm2_?.wav","OLD voxcpm2 fast-ref":"/mnt/c/cluster/owner_out/fast_myvoice_voxcpm2_?.wav"}
for p in sorted(glob.glob(O+"*_?.wav")):
    k=os.path.basename(p)[:-6]; G.setdefault("NEW "+k,O+k+"_?.wav")
res={}
for name,pat in G.items():
    fs=sorted(glob.glob(pat)); 
    if not fs: continue
    s=[float(np.mean([emb(f)@h for h in HO])) for f in fs]; res[name]=dict(mean=round(float(np.mean(s)),3),each=[round(v,3) for v in s])
    print(f"{name:36s} mean {res[name]['mean']:.3f}  {res[name]['each']}",flush=True)
json.dump(res,open(O+"t1_scores.json","w"),indent=1)
