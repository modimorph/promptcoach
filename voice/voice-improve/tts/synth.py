from __future__ import annotations

import os
import tempfile
import time

import numpy as np

from . import audio as A


class RefSynth:
    name = "ref-smoke"
    smoke = True

    def voice_state(self, ref, key):
        return np.asarray(ref, dtype=np.float32)

    def generate(self, state, text):
        return state, A.SR, None


class PocketSynth:
    name = "pocket"
    smoke = False

    def __init__(self):
        try:
            from pocket_tts import TTSModel
        except ImportError as e:
            raise RuntimeError(f"pocket_tts not importable here (run in WSL ~/tts): {e}")
        self._m = TTSModel.load_model()
        self.sr = int(self._m.sample_rate)

    def voice_state(self, ref, key):
        import soundfile as sf
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, f"{key}.wav")
            sf.write(p, np.asarray(ref, dtype=np.float32), A.SR, subtype="PCM_16")
            return self._m.get_state_for_audio_prompt(p)

    def generate(self, state, text):
        t0 = time.perf_counter()
        first, chunks = None, []
        for ch in self._m.generate_audio_stream(state, text):
            if first is None:
                first = (time.perf_counter() - t0) * 1000.0
            chunks.append(np.asarray(ch.detach().cpu().numpy() if hasattr(ch, "detach") else ch, dtype=np.float32).ravel())
        return (np.concatenate(chunks) if chunks else np.zeros(0, np.float32)), self.sr, first


def make(name: str):
    if name == "pocket":
        return PocketSynth()
    if name in ("ref", "smoke"):
        return RefSynth()
    raise ValueError(f"unknown synth {name}")
