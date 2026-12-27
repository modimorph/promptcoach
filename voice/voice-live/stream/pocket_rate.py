import sys, numpy as np, torch, time
sys.path.insert(0, "live"); import live
from pocket_tts import TTSModel
torch.set_num_threads(4)
m = TTSModel.load_model(config="pocket/config.yaml")
v = m.get_state_for_audio_prompt(live.resolve_voice(live.read_voice_conf()))
def env(t, **kw):
    t0 = time.time(); a = torch.cat(list(m.generate_audio_stream(v, t, **kw))).numpy(); dt = time.time() - t0
    n = len(a) // 240; r = np.sqrt((a[:n*240].reshape(n, 240)**2).mean(1)) > 0.008
    s = "".join("#" if x else "." for x in r)
    print(f"{len(a)/24000:.2f}s gen {dt:.2f}s words {len(t.split())} | {t}\n  {s}")
env("we tried many,", frames_after_eos=1)
env("okay so the plan is we compared three tools, the oldest was too slow, the newer one looked fine but cost a lot, so in the end we picked the open tool", frames_after_eos=1)
env("Okay, so the thing", frames_after_eos=1)
env("is, uh,", frames_after_eos=1)
print(m.pad_with_spaces_for_short_inputs, m.model_recommended_frames_after_eos, m._MIN_FRAMES_BEFORE_EOS, getattr(m, "_TOKENS_PER_SECOND_ESTIMATE", None))
