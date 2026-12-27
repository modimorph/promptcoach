import sys, numpy as np, torch, soundfile as sf
sys.path.insert(0, "live"); import live
from stream import voiced_frames
from scipy.signal import resample_poly
from pocket_tts import TTSModel
torch.set_num_threads(4)
m = TTSModel.load_model(config="pocket/config.yaml")
v = m.get_state_for_audio_prompt(live.resolve_voice(live.read_voice_conf()))
stt = live.STT()
want = {"uh": ["Uh,", "Uhh,", "Uh..."], "um": ["Um,", "Umm,", "Um..."], "hmm": ["Hmm,", "Hmm..."]}
ok_words = {"uh": {"uh", "ah", "uhh"}, "um": {"um", "umm", "mm"}, "hmm": {"hmm", "hm", "mm", "mhm"}}
thr = 10 ** (-40 / 20)
for k, texts in want.items():
    best = None
    for i in range(10):
        t = texts[i % len(texts)]
        torch.manual_seed(i)
        a = resample_poly(torch.cat(list(m.generate_audio_stream(v, t))).numpy(), 2, 1).astype(np.float32)
        idx = voiced_frames(a, thr)
        if len(idx) < 15:
            continue
        seg = a[max(0, idx[0] * 480 - 240):(idx[-1] + 1) * 480 + 240]
        heard = stt.transcribe(resample_poly(np.concatenate([np.zeros(4800, np.float32), seg, np.zeros(4800, np.float32)]), 1, 3).astype(np.float32))
        hw = {w.strip(".,!?").lower() for w in heard.split()}
        good = bool(hw & ok_words[k])
        print(k, t, i, f"{len(seg)/48000:.2f}s", repr(heard), "OK" if good else "")
        if good and 0.2 <= len(seg) / 48000 <= 0.8 and (best is None or abs(len(seg) / 48000 - 0.4) < abs(len(best) / 48000 - 0.4)):
            best = seg
    if best is not None:
        f = np.linspace(0, 1, 240, dtype=np.float32); best[:240] *= f; best[-240:] *= f[::-1]
        sf.write(f"voice/fillers/{k}.wav", best, 48000, subtype="PCM_16"); print("WROTE", k, f"{len(best)/48000:.2f}s")
    else:
        print("NO TAKE", k)
