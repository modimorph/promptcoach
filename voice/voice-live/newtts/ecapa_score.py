import glob,os,sys,json,torch,soundfile as sf,torchaudio
from speechbrain.inference.speaker import EncoderClassifier
c=EncoderClassifier.from_hparams("speechbrain/spkrec-ecapa-voxceleb",savedir=os.path.expanduser("~/.cache/sb_ecapa"),run_opts={"device":"cpu"})
def emb(p):
    x,sr=sf.read(p,dtype="float32")
    if x.ndim>1:x=x.mean(1)
    x=torchaudio.functional.resample(torch.tensor(x),sr,16000)[None]
    return torch.nn.functional.normalize(c.encode_batch(x).squeeze(),dim=0)
refs={"short":emb("/mnt/c/cluster/zref_short.wav"),"long":emb("/mnt/c/cluster/zref_long.wav")}
res={"ref_short_vs_long":round(float(refs["short"]@refs["long"]),3)}
for f in sorted(glob.glob(sys.argv[1])):
    e=emb(f); res[os.path.basename(f)]={k:round(float(e@v),3) for k,v in refs.items()}
print(json.dumps(res,indent=1))
