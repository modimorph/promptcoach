import os,sys,time,json,torch,soundfile as sf
from pocket_tts import TTSModel
from pocket_tts.models.model_state import export_model_state
V="/Users/user/cluster/voice-live/"; texts=json.load(open(V+"newtts/texts.json"))
m=TTSModel.load_model(); res={}
for var in sys.argv[1:]:
    t0=time.perf_counter(); st=m.get_state_for_audio_prompt(V+f"voice/t1/ref_{var}.wav"); enc=time.perf_counter()-t0
    export_model_state(st,V+f"voice/t1/pocket_{var}.safetensors"); print(var,"encode s",round(enc,1),flush=True)
    for k,t in texts.items():
        ch=[]; t0=time.perf_counter()
        for c in m.generate_audio_stream(st,t): ch.append(c)
        a=torch.cat(ch).squeeze().numpy(); dt=time.perf_counter()-t0
        sf.write(V+f"samples/t1/pocket_{var}_{k}.wav",a,m.sample_rate); res[f"{var}_{k}"]=round(dt/(len(a)/m.sample_rate),3); print(var,k,res[f"{var}_{k}"],flush=True)
json.dump(res,open(V+"samples/t1/pocket_rtf.json","w"))
