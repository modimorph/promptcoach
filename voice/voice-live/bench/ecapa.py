import torch,torchaudio,sys
from speechbrain.inference.speaker import EncoderClassifier
m=EncoderClassifier.from_hparams(source="speechbrain/spkrec-ecapa-voxceleb",run_opts={"device":"cpu"})
def emb(p):
    w,sr=torchaudio.load(p); w=w.mean(0,keepdim=True)
    if sr!=16000: w=torchaudio.functional.resample(w,sr,16000)
    return m.encode_batch(w).squeeze()
r=emb("/mnt/c/cluster/standin_ref.wav")
for p in sys.argv[1:]:
    print("ECAPA cos",p,float(torch.nn.functional.cosine_similarity(r,emb(p),dim=0)))
