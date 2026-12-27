#!/usr/bin/env python3
import sys, time, pathlib, torch, soundfile as sf
from pocket_tts import TTSModel
H = pathlib.Path(__file__).parent
def load():
    m = TTSModel.load_model(config=H/"pocket/config.yaml")
    v = m.get_state_for_audio_prompt(H/"pocket/languages/english/embeddings/alba.safetensors")
    return m, v
if __name__ == "__main__":
    m, v = load(); t0 = time.perf_counter(); ch = []
    for i, c in enumerate(m.generate_audio_stream(v, sys.argv[1])):
        if i == 0: print(f"first audio {1000*(time.perf_counter()-t0):.0f} ms")
        ch.append(c)
    a = torch.cat(ch).squeeze().numpy(); out = sys.argv[2] if len(sys.argv) > 2 else str(H/"samples/say.wav")
    sf.write(out, a, m.sample_rate); print(out, f"{len(a)/m.sample_rate:.1f}s audio, {time.perf_counter()-t0:.1f}s")
