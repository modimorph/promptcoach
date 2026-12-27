import os
from pathlib import Path

from . import audio as A

DEFAULT_PATH = os.environ.get("ASR_HF_PATH", "/mnt/c/models/asr/qwen3-asr-1.7b-hf")
END = "<|im_end|>"


class HFASR:
    def __init__(self, path: str = DEFAULT_PATH, device: str = "cuda", adapter: str | None = None, dtype="bfloat16"):
        import torch
        from transformers import AutoProcessor, Qwen3ASRForConditionalGeneration
        self.torch = torch
        self.proc = AutoProcessor.from_pretrained(path)
        self.model = Qwen3ASRForConditionalGeneration.from_pretrained(path, dtype=getattr(torch, dtype)).to(device).eval()
        self.device = device
        if adapter:
            from peft import PeftModel
            self.model = PeftModel.from_pretrained(self.model, adapter).eval()

    def prompt_inputs(self, wav, language: str | None = "English", context: str | None = None):
        kw = {"language": [language] if language else None, "prompt": [context] if context else None}
        return self.proc.apply_transcription_request(audio=[wav], **kw)

    def target_ids(self, text: str):
        return self.proc.tokenizer(text + END, add_special_tokens=False, return_tensors="pt").input_ids

    def build(self, wav, text: str, language="English", context=None):
        t = self.torch
        enc = self.prompt_inputs(wav, language, context)
        tgt = self.target_ids(text)
        ids = t.cat([enc["input_ids"], tgt], dim=1)
        labels = t.cat([t.full_like(enc["input_ids"], -100), tgt], dim=1)
        out = {k: v for k, v in enc.items() if k not in ("input_ids", "attention_mask")}
        out.update(input_ids=ids, attention_mask=t.ones_like(ids), labels=labels)
        return out

    def _move(self, v):
        if not hasattr(v, "to"):
            return v
        if getattr(v, "is_floating_point", lambda: False)():
            return v.to(self.device, dtype=self.model.dtype)
        return v.to(self.device)

    def logprob(self, wav, text: str, language="English", context=None) -> float:
        t = self.torch
        b = self.build(wav, text, language, context)
        labels = b.pop("labels").to(self.device)
        with t.no_grad():
            out = self.model(**{k: self._move(v) for k, v in b.items()})
        logits = out.logits[:, :-1].float()
        tgt = labels[:, 1:]
        lp = t.log_softmax(logits, dim=-1)
        mask = tgt != -100
        tok = lp.gather(-1, tgt.clamp(min=0).unsqueeze(-1)).squeeze(-1)
        return float((tok * mask).sum())

    def transcribe(self, wav, language: str | None = "English", context: str | None = None, max_new_tokens: int = 512) -> str:
        t = self.torch
        enc = self.prompt_inputs(wav, language, context)
        enc = {k: self._move(v) for k, v in enc.items()}
        with t.no_grad():
            gen = self.model.generate(**enc, max_new_tokens=max_new_tokens, do_sample=False)
        new = gen[:, enc["input_ids"].shape[1]:]
        txt = self.proc.tokenizer.batch_decode(new, skip_special_tokens=True)[0]
        if "<asr_text>" in txt:
            txt = txt.split("<asr_text>", 1)[1]
        return txt.strip()

    def transcribe_file(self, path, **kw) -> str:
        return self.transcribe(A.load(path), **kw)


def acoustic_scorer(asr: HFASR, language="English"):
    cache = {}

    def score(audio_path: Path, raw: str, fixed: str):
        k = str(audio_path)
        if k not in cache:
            cache[k] = A.load(audio_path)
        wav = cache[k]
        return round(asr.logprob(wav, fixed, language) - asr.logprob(wav, raw, language), 4)
    return score
