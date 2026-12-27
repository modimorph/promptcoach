import sys, torch
from transformers import AutoProcessor, AutoModelForMultimodalLM
d, wav = sys.argv[1], sys.argv[2]
dev = "cpu"
p = AutoProcessor.from_pretrained(d)
m = AutoModelForMultimodalLM.from_pretrained(d, dtype=torch.float32).to(dev).eval()
print("device", dev, "class", type(m).__name__)
for prompt in (None, "Vocabulary: Kubernetes, Grafana, Hammerspoon, Qwen3-ASR."):
    kw = dict(audio=wav, language="English")
    if prompt: kw["prompt"] = prompt
    x = p.apply_transcription_request(**kw).to(m.device, m.dtype)
    with torch.no_grad(): o = m.generate(**x, max_new_tokens=128)
    print(repr(prompt), "->", p.decode(o[:, x["input_ids"].shape[1]:], return_format="transcription_only")[0])
