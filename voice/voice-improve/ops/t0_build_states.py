#!/usr/bin/env python3
import argparse, glob, os, tempfile, time
import torch, soundfile as sf
from pocket_tts import TTSModel, export_model_state
ap = argparse.ArgumentParser()
ap.add_argument("--weights", required=True); ap.add_argument("--refs", required=True); ap.add_argument("--out", required=True)
ap.add_argument("--n", type=int, default=10); ap.add_argument("--say"); ap.add_argument("--seed", type=int, default=1)
ap.add_argument("--threads", type=int, default=4)
a = ap.parse_args()
torch.set_num_threads(a.threads)
cfg = ("weights_path: " + a.weights + "\nweights_path_without_voice_cloning: " + a.weights + "\n")
base = os.path.join(os.path.dirname(__import__("pocket_tts").__file__), "config", "english.yaml")
if os.path.exists(base):
    txt = open(base).read().splitlines()
    txt = [l for l in txt if not l.startswith("weights_path")]
    cfg += "\n".join(txt) + "\n"
else:
    raise SystemExit("no base config: " + base)
cp = tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False); cp.write(cfg); cp.close()
m = TTSModel.load_model(config=cp.name)
os.makedirs(a.out, exist_ok=True)
for i, r in enumerate(sorted(glob.glob(os.path.join(a.refs, "ref_*.flac")))[: a.n]):
    t = time.time()
    x, sr = sf.read(r, dtype="float32"); x = x if x.ndim == 1 else x.mean(1)
    w = torch.tensor(x)[None]
    if sr != m.sample_rate:
        import torchaudio; w = torchaudio.functional.resample(w, sr, m.sample_rate)
    st = m.get_state_for_audio_prompt(w)
    export_model_state(st, os.path.join(a.out, f"cand_{i:02d}.safetensors"))
    msg = f"cand_{i:02d} built {time.time()-t:.1f}s"
    if a.say:
        torch.manual_seed(a.seed)
        au = m.generate_audio(st, a.say)
        sf.write(os.path.join(a.out, f"cand_{i:02d}.wav"), au.squeeze().numpy(), m.sample_rate); msg += " + wav"
    print(msg, flush=True)
