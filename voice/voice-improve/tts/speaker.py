from __future__ import annotations

import numpy as np

from . import audio as A

MAX_DOWNLOAD_BYTES = 1_000_000_000
HF_WAVLM = "microsoft/wavlm-base-plus-sv"
SB_ECAPA = "speechbrain/spkrec-ecapa-voxceleb"
SB_XVECTOR = "speechbrain/spkrec-xvect-voxceleb"


class TooBig(RuntimeError):
    pass


class Unavailable(RuntimeError):
    pass


def _unit(v) -> np.ndarray:
    v = np.asarray(v, dtype=np.float64).ravel()
    return v / (np.linalg.norm(v) + 1e-12)


def cosine(a, b) -> float:
    return float(_unit(a) @ _unit(b))


def hf_repo_bytes(repo: str) -> int | None:
    try:
        from huggingface_hub import HfApi
        info = HfApi().model_info(repo, files_metadata=True)
        return int(sum((s.size or 0) for s in info.siblings))
    except Exception:
        return None


def check_size(repo: str, limit: int = MAX_DOWNLOAD_BYTES, size_fn=hf_repo_bytes, cached: bool = False) -> int:
    if cached:
        return 0
    n = size_fn(repo)
    if n is None:
        raise Unavailable(f"cannot read the size of {repo}; not downloading blind")
    if n > limit:
        raise TooBig(f"{repo} is {n} bytes > {limit}: stop and report, download only with the user's approval")
    return n


class MfccEmbedder:
    name, dim = "mfcc", 64

    def __init__(self, n_mels: int = 32):
        self.n_mels = n_mels
        self._fb = None

    def _bank(self, n_fft: int = 512) -> np.ndarray:
        if self._fb is None:
            hz = lambda m: 700 * (10 ** (m / 2595) - 1)
            mel = lambda f: 2595 * np.log10(1 + f / 700)
            pts = hz(np.linspace(mel(50), mel(A.SR / 2), self.n_mels + 2))
            bins = np.floor((n_fft + 1) * pts / A.SR).astype(int)
            fb = np.zeros((self.n_mels, n_fft // 2 + 1))
            for i in range(self.n_mels):
                l, c, r = bins[i], bins[i + 1], bins[i + 2]
                for k in range(l, c):
                    fb[i, k] = (k - l) / max(1, c - l)
                for k in range(c, r):
                    fb[i, k] = (r - k) / max(1, r - c)
            self._fb = fb
        return self._fb

    def embed(self, wav) -> np.ndarray:
        x = np.asarray(wav, dtype=np.float32)
        if len(x) < A.FRAME * 4:
            x = np.pad(x, (0, A.FRAME * 4 - len(x)))
        n = 1 + (len(x) - 400) // 160
        idx = np.arange(400)[None, :] + 160 * np.arange(n)[:, None]
        spec = np.abs(np.fft.rfft(x[idx] * np.hanning(400), n=512, axis=1)) ** 2
        db = np.log(spec @ self._bank().T + 1e-8)
        db = db[db.mean(1) > np.percentile(db.mean(1), 30)]
        return _unit(np.concatenate([db.mean(0), db.std(0)]))


class SpeechbrainEmbedder:
    def __init__(self, source: str, name: str, savedir: str):
        try:
            from speechbrain.inference.speaker import EncoderClassifier
        except ImportError as e:
            raise Unavailable(f"speechbrain missing: {e}")
        self.name = name
        self._c = EncoderClassifier.from_hparams(source=source, savedir=savedir, run_opts={"device": "cpu"})
        self.dim = None

    def embed(self, wav) -> np.ndarray:
        import torch
        v = self._c.encode_batch(torch.tensor(np.asarray(wav, dtype="float32"))[None]).squeeze().detach().cpu().numpy()
        self.dim = len(v)
        return _unit(v)


class WavLMEmbedder:
    name = "wavlm"

    def __init__(self, repo: str = HF_WAVLM, size_fn=hf_repo_bytes):
        try:
            import torch  # noqa: F401
            from transformers import AutoFeatureExtractor, WavLMForXVector
        except ImportError as e:
            raise Unavailable(f"transformers missing: {e}")
        try:
            self._fe = AutoFeatureExtractor.from_pretrained(repo, local_files_only=True)
            self._m = WavLMForXVector.from_pretrained(repo, local_files_only=True).eval()
        except Exception:
            check_size(repo, size_fn=size_fn)
            self._fe = AutoFeatureExtractor.from_pretrained(repo)
            self._m = WavLMForXVector.from_pretrained(repo).eval()
        self.dim = int(self._m.config.xvector_output_dim)

    def embed(self, wav) -> np.ndarray:
        import torch
        inp = self._fe(np.asarray(wav, dtype="float32"), sampling_rate=A.SR, return_tensors="pt", padding=True)
        with torch.no_grad():
            return _unit(self._m(**inp).embeddings[0].numpy())


def selector(savedir: str = "~/.cache/sb_ecapa"):
    import os
    return SpeechbrainEmbedder(SB_ECAPA, "ecapa", os.path.expanduser(savedir))


def scorer(prefer: str = "wavlm", allow_smoke: bool = False, size_fn=hf_repo_bytes):
    import os
    tried = []
    for n in (prefer, "xvector"):
        try:
            if n == "wavlm":
                return WavLMEmbedder(size_fn=size_fn)
            if n == "xvector":
                return SpeechbrainEmbedder(SB_XVECTOR, "xvector", os.path.expanduser("~/.cache/sb_xvector"))
        except TooBig:
            raise
        except Exception as e:
            tried.append(f"{n}: {type(e).__name__}")
    if allow_smoke:
        return MfccEmbedder()
    raise Unavailable("no second speaker model available (" + "; ".join(tried) + ")")
