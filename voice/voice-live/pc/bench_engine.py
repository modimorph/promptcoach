import sys, time, types, statistics as st
import os
R = os.environ.get("VL_ROOT", "/mnt/c")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vl_tts_server as V
a = types.SimpleNamespace(weights=R + "/models/pocket/english", voice=R + "/cluster/voice-live/voice/owner_pocket_long.safetensors",
                          device=sys.argv[1], threads=int(sys.argv[2]), keepwarm_s=0)
e = V.Engine(a)
S = ["Hi, Sam, I have a question.", "So how would you say the project is going this month?", "Are you there?",
     "I am not sure how to say that we follow the usual steps.", "Um.", "We're going to finish it by Friday, but it's a lot of work.",
     "Thanks everyone, let's move to the next topic.", "Could you share your screen, please?", "I think the numbers look good, but the timeline worries me.",
     "Okay, let me check and come back to you."] * 2
fr, rtf = [], []
for s in S:
    t0 = time.perf_counter(); first = None; n = 0
    for ch in e.model.generate_audio_stream(e.voice, s, frames_after_eos=1):
        if first is None: first = (time.perf_counter() - t0) * 1e3
        n += ch.numel()
    dt = time.perf_counter() - t0; fr.append(first); rtf.append(dt / (n / e.sr))
fr.sort()
print(f"RESULT device={a.device} threads={a.threads} load_ms={e.load_ms} warm_ms={e.warm_ms} first_p50={fr[len(fr)//2]:.0f} first_p90={fr[int(len(fr)*0.9)]:.0f} first_max={fr[-1]:.0f} rtf_p50={st.median(rtf):.3f}", flush=True)
