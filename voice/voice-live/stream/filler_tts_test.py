import sys, pathlib, numpy as np, soundfile as sf, torch, subprocess, json
sys.path.insert(0, "live"); import live
from pocket_tts import TTSModel
torch.set_num_threads(4)
m = TTSModel.load_model(config="pocket/config.yaml")
v = m.get_state_for_audio_prompt(live.resolve_voice(live.read_voice_conf()))
T = {"a": "So, uh, yesterday I was, um, talking with the client.", "b": "Hmm, I think we can give them, uh, ten percent.",
     "c": "Umm, the new version is, uhh, ready.", "d": "Uh,", "e": "Um,", "f": "Hmm,"}
for k, t in T.items():
    a = torch.cat(list(m.generate_audio_stream(v, t))).numpy()
    sf.write(f"stream/test/filler_{k}.wav", a, m.sample_rate)
    raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", f"stream/test/filler_{k}.wav", "-ar", "16000", "-ac", "1", "-f", "s16le", "-"], capture_output=True).stdout
    p = subprocess.run(["stream/swift/applestt", "st"], input=raw, capture_output=True)
    fin = [json.loads(l) for l in p.stdout.decode().splitlines() if '"final":true' in l.replace(" ", "")]
    print(k, round(len(a) / m.sample_rate, 2), "s |", t, "=>", " ".join(d["text"] for d in fin))
