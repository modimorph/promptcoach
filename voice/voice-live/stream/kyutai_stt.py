#!/usr/bin/env python3
import json
import pathlib
import sys
import time

import mlx.core as mx
import mlx.nn as nn
import numpy as np
import rustymimi
import sentencepiece
from moshi_mlx import models, utils
from scipy.signal import resample_poly


def emit(d):
    sys.stdout.write(json.dumps(d) + "\n")
    sys.stdout.flush()


def main():
    d = pathlib.Path(sys.argv[1]).expanduser()
    cfg = json.loads((d / "config.json").read_text())
    stt = cfg.get("stt_config", {})
    mimi_w = next(d.glob("mimi*.safetensors"))
    lm_w = d / cfg.get("moshi_name", "model.safetensors")
    tok = next(d.glob("tokenizer*.model"))
    lmc = models.LmConfig.from_config_dict(cfg)
    model = models.Lm(lmc)
    model.set_dtype(mx.bfloat16)
    if str(lm_w).endswith(".q4.safetensors"):
        nn.quantize(model, bits=4, group_size=32)
    elif str(lm_w).endswith(".q8.safetensors"):
        nn.quantize(model, bits=8, group_size=64)
    model.load_weights(str(lm_w), strict=True)
    sp = sentencepiece.SentencePieceProcessor(str(tok))
    other = lmc.other_codebooks
    mimi = rustymimi.Tokenizer(str(mimi_w), num_codebooks=max(lmc.generated_codebooks, other))
    ct = model.condition_provider.condition_tensor("description", "very_good") if model.condition_provider is not None else None
    model.warmup(ct)
    delay = float(stt.get("audio_delay_seconds", 0.5))
    gen = models.LmGen(model=model, max_steps=100000, text_sampler=utils.Sampler(top_k=25, temp=0.0),
                       audio_sampler=utils.Sampler(top_k=250, temp=0.0), cfg_coef=1.0, check=False)
    emit({"ready": True, "module": "kyutai", "delay_s": delay})
    buf24 = np.zeros(0, np.float32)
    prefix = int(float(stt.get("audio_silence_prefix_seconds", 0.0)) * 24000)
    if prefix:
        buf24 = np.zeros(prefix, np.float32)
    fed = -prefix
    word, words_out = "", []
    pending16 = b""
    eof = False
    flush_left = int((delay + 1.0) * 24000)

    def step(frame):
        nonlocal word, fed
        t0 = time.perf_counter()
        toks = mimi.encode_step(frame[None, None, :])
        toks = mx.array(toks).transpose(0, 2, 1)[:, :, :other]
        tt = gen.step(toks[0], ct)[0].item()
        fed += 1920
        ms = (time.perf_counter() - t0) * 1e3
        if tt in (0, 3):
            return
        piece = sp.id_to_piece(tt)
        if piece.startswith("▁") and word:
            a1 = max(0.0, fed / 24000 - delay)
            emit({"final": True, "text": word, "a0": a1, "a1": a1, "words": [], "step_ms": round(ms, 1)})
            word = ""
        word += piece.replace("▁", "")

    while True:
        if not eof:
            chunk = sys.stdin.buffer.read1(3200) if hasattr(sys.stdin.buffer, "read1") else sys.stdin.buffer.read(3200)
            if not chunk:
                eof = True
            else:
                pending16 += chunk
                n = len(pending16) // 2 * 2
                a16 = np.frombuffer(pending16[:n], "<i2").astype(np.float32) / 32768
                pending16 = pending16[n:]
                buf24 = np.concatenate([buf24, resample_poly(a16, 3, 2).astype(np.float32)])
        if eof:
            if flush_left <= 0:
                break
            buf24 = np.concatenate([buf24, np.zeros(1920, np.float32)])
            flush_left -= 1920
        while len(buf24) >= 1920:
            step(buf24[:1920])
            buf24 = buf24[1920:]
    if word:
        emit({"final": True, "text": word, "a0": fed / 24000, "a1": fed / 24000, "words": []})
    emit({"eof": True})


if __name__ == "__main__":
    main()
