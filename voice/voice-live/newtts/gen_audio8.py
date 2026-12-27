import sys,os,json,time,torch,soundfile as sf
tag=sys.argv[1]
from transformers import AutoModel, AutoProcessor
D="/home/user/newtts/audio8/Audio8-TTS-Preview-0.1b"; OUT="/mnt/c/cluster/newtts_out/"
texts=json.load(open("/mnt/c/cluster/newtts_texts.json"))
refs={"short":("/mnt/c/cluster/zref_short.wav",open("/mnt/c/cluster/zref_short.txt").read().strip()),"long":("/mnt/c/cluster/zref_long.wav",open("/mnt/c/cluster/zref_long.txt").read().strip())}
t0=time.time(); pr=AutoProcessor.from_pretrained(D,trust_remote_code=True)
m=AutoModel.from_pretrained(D,trust_remote_code=True,dtype=torch.bfloat16).eval().cuda(); load=time.time()-t0
def gen(t,ref):
    inp=pr(text=[t],reference_audio=[ref[0]],reference_text=[ref[1]],return_tensors="pt"); inp={k:v.cuda() for k,v in inp.items()}
    with torch.inference_mode():
        o=m.generate(**inp,max_new_tokens=512,temperature=0.7,top_p=0.9,top_k=50,do_sample=True,return_dict_in_generate=True)
        w,l=m.decode_audio(o.codes)
    torch.cuda.synchronize(); return w[0,:int(l[0])].float().cpu().numpy()
gen("Warm up.",refs["short"]); res={"load_s":round(load,1)}
for rn,ref in refs.items():
    for k,t in texts.items():
        t0=time.time(); a=gen(t,ref); dt=time.time()-t0; d=len(a)/m.config.codec_sample_rate
        sf.write(f"{OUT}audio8_{tag}_{rn}_{k}.wav",a,m.config.codec_sample_rate)
        res[f"{rn}_{k}"]=dict(gen_s=round(dt,2),audio_s=round(d,2),rtf=round(dt/d,3)); print(rn,k,res[f"{rn}_{k}"],flush=True)
res["peak_vram_gb"]=round(torch.cuda.max_memory_allocated()/1e9,2)
json.dump(res,open(f"{OUT}audio8_{tag}.json","w"),indent=1); print(res)
