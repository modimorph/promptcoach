import json
import sys
import tempfile
from pathlib import Path

import mlx.core as mx
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asrlab import export_mlx as X, parity as P, safet  # noqa: E402

base_full = X.base_dir()
src = safet.Reader(base_full / "model.safetensors")
T = "model.layers.0.self_attn.q_proj"
td = Path(tempfile.mkdtemp(prefix="mlxexp-"))
mini = td / "base"; mini.mkdir()
keep = [T + ".weight", T + ".scales", T + ".biases", "model.layers.0.input_layernorm.weight"]


class Sub(safet.Reader):
    def __init__(self, r, keys):
        self.path, self.base, self.meta = r.path, r.base, r.meta
        self.header = {k: r.header[k] for k in keys}


safet.write(mini / "model.safetensors", Sub(src, keep), {}, meta={"format": "mlx"})
(mini / "config.json").write_text((base_full / "config.json").read_text())
r2 = safet.Reader(mini / "model.safetensors")
assert all(r2.raw(k) == src.raw(k) for k in keep), "safet copy not byte-identical"
print("PASS safet: byte-identical copy of 4 tensors")


def make_adapter(d: Path, scale_b: float):
    d.mkdir()
    rng = np.random.default_rng(0)
    A = rng.standard_normal((16, 2048)).astype(np.float32) * 0.01
    B = rng.standard_normal((2048, 16)).astype(np.float32) * scale_b
    k = "base_model.model.model.language_model.layers.0.self_attn.q_proj"
    import struct
    tensors = {k + ".lora_A.weight": A, k + ".lora_B.weight": B}
    hdr, off, blobs = {}, 0, []
    for name, a in tensors.items():
        b = a.tobytes(); hdr[name] = {"dtype": "F32", "shape": list(a.shape), "data_offsets": [off, off + len(b)]}
        off += len(b); blobs.append(b)
    hb = json.dumps(hdr).encode(); hb += b" " * ((8 - len(hb) % 8) % 8)
    (d / "adapter_model.safetensors").write_bytes(struct.pack("<Q", len(hb)) + hb + b"".join(blobs))
    (d / "adapter_config.json").write_text(json.dumps({"r": 16, "lora_alpha": 32}))
    return A, B


def deq(r, t):
    q = json.loads((mini / "config.json").read_text())["quantization"]
    return np.array(mx.dequantize(mx.array(r.numpy(t + ".weight")), mx.array(r.numpy(t + ".scales")),
                                  mx.array(r.numpy(t + ".biases")), group_size=q["group_size"], bits=q["bits"]).astype(mx.float32))


W0 = deq(r2, T)
make_adapter(td / "ad0", 0.0)
X.merge(td / "ad0", td / "m0", base=mini, min_free_gb=0.5)
m0 = safet.Reader(td / "m0/model.safetensors")
d0 = np.abs(deq(m0, T) - W0).max()
same_q = np.mean(m0.numpy(T + ".weight") == r2.numpy(T + ".weight"))
assert d0 == 0 and same_q == 1.0, (d0, same_q)
qn, sn, bn = X.quantize(W0, 64)
rq = float(np.linalg.norm(X.dequant(qn, sn, bn, 64) - W0) / np.linalg.norm(W0))
assert rq <= 0.003, rq
print(f"PASS requantisation noise {rq:.4f} (<= 0.003)")
assert np.abs(X.dequant(r2.numpy(T + ".weight"), r2.numpy(T + ".scales"), r2.numpy(T + ".biases"), 64) - W0).max() < 1e-6
assert m0.raw("model.layers.0.input_layernorm.weight") == r2.raw("model.layers.0.input_layernorm.weight")
print(f"PASS zero adapter: max |dW| {d0:.2e}, packed words identical {same_q:.4f}, untouched tensor byte-identical")
A, B = make_adapter(td / "ad1", 0.05)
info = X.merge(td / "ad1", td / "m1", base=mini, min_free_gb=0.5)
m1 = safet.Reader(td / "m1/model.safetensors")
want = W0 + 2.0 * (B @ A)
s_mac = P.sketch_mlx(td / "m1", [T])
s_ref = {T: P.sketch(T, want)}
s_ref2 = P.sketch_mlx_plus_adapter(mini, td / "ad1", [T])
assert abs(np.array(s_ref2[T]) - np.array(s_ref[T])).max() < 1e-2 * np.abs(np.array(s_ref[T])).max()
c = P.compare(s_mac, s_ref)
s_base = {T: P.sketch(T, W0)}
c_base = P.compare(s_mac, s_base)
assert c["pass"], c
assert c_base["max_rel"] > 0.05, c_base
print(f"PASS merge: rel delta {info['rel_delta_mean']:.3f}; sketch rel err vs W+sBA {c['max_rel']:.4f} (<= 0.01); "
      f"vs base {c_base['max_rel']:.3f}")
bad = td / "adbad"; make_adapter(bad, 0.0)
cfg = (bad / "adapter_model.safetensors").read_bytes().replace(b"layers.0.self_attn.q_proj", b"layers.0.self_attn.x_proj")
(bad / "adapter_model.safetensors").write_bytes(cfg)
try:
    X.merge(bad, td / "mbad", base=mini, min_free_gb=0.5)
    print("FAIL P1: unmapped key accepted"); sys.exit(1)
except SystemExit as e:
    assert "P1 fail" in str(e), e
    print("PASS P1: unmapped key -> hard fail")
import hashlib
X.merge(td / "ad1", td / "m1b", base=mini, min_free_gb=0.5)
h = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()  # noqa: E731
assert h(td / "m1/model.safetensors") == h(td / "m1b/model.safetensors")
print("PASS deterministic merge (sha256 equal)")
print("ALL PASS")
