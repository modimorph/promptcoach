#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import struct
from pathlib import Path

ALIGN = 32
T_UINT32, T_FLOAT32, T_STRING = 4, 6, 8
GGML_F16 = 1


def s(x: str) -> bytes:
    b = x.encode()
    return struct.pack("<Q", len(b)) + b


def kv(key: str, typ: int, val) -> bytes:
    out = s(key) + struct.pack("<I", typ)
    if typ == T_STRING:
        return out + s(val)
    if typ == T_UINT32:
        return out + struct.pack("<I", val)
    if typ == T_FLOAT32:
        return out + struct.pack("<f", val)
    raise ValueError(typ)


def targets(cfg: dict, which: set[str]) -> list[tuple[str, int, int]]:
    t = cfg.get("text_config", cfg)
    h, i = t["hidden_size"], t["intermediate_size"]
    hq, hkv = t["num_attention_heads"], t["num_key_value_heads"]
    d = t.get("head_dim") or h // hq
    kinds = t.get("layer_types") or ["full_attention"] * t["num_hidden_layers"]
    gate = bool(t.get("attn_output_gate"))
    out = []
    for n, kind in enumerate(kinds):
        if "mlp" in which:
            out += [(f"blk.{n}.ffn_gate.weight", h, i), (f"blk.{n}.ffn_up.weight", h, i),
                    (f"blk.{n}.ffn_down.weight", i, h)]
        if "attn" in which and kind == "full_attention":
            out += [(f"blk.{n}.attn_q.weight", h, hq * d * (2 if gate else 1)),
                    (f"blk.{n}.attn_k.weight", h, hkv * d), (f"blk.{n}.attn_v.weight", h, hkv * d),
                    (f"blk.{n}.attn_output.weight", hq * d, h)]
    return out


def write(path: Path, arch: str, rank: int, alpha: float, tens: list[tuple[str, int, int]]) -> int:
    infos, sizes = [], []
    for name, k_in, n_out in tens:
        infos.append((f"{name}.lora_a", [k_in, rank]))
        infos.append((f"{name}.lora_b", [rank, n_out]))
    header = b"GGUF" + struct.pack("<IQQ", 3, len(infos), 5)
    header += kv("general.architecture", T_STRING, arch)
    header += kv("general.type", T_STRING, "adapter")
    header += kv("general.name", T_STRING, "coach-dummy-zero-lora")
    header += kv("adapter.type", T_STRING, "lora")
    header += kv("adapter.lora.alpha", T_FLOAT32, float(alpha))
    off = 0
    ti = b""
    for name, ne in infos:
        nbytes = ne[0] * ne[1] * 2
        ti += s(name) + struct.pack("<I", len(ne)) + b"".join(struct.pack("<Q", x) for x in ne)
        ti += struct.pack("<IQ", GGML_F16, off)
        sizes.append(nbytes)
        off += (nbytes + ALIGN - 1) // ALIGN * ALIGN
    head = header + ti
    pad = (-len(head)) % ALIGN
    with path.open("wb") as f:
        f.write(head + b"\0" * pad)
        for nbytes in sizes:
            f.write(b"\0" * ((nbytes + ALIGN - 1) // ALIGN * ALIGN))
    return path.stat().st_size


def read_back(path: Path) -> tuple[int, int, list[str]]:
    b = path.read_bytes()
    assert b[:4] == b"GGUF", "bad magic"
    ver, nt, nkv = struct.unpack_from("<IQQ", b, 4)
    assert ver == 3
    p, keys = 24, []
    for _ in range(nkv):
        (ln,) = struct.unpack_from("<Q", b, p)
        keys.append(b[p + 8:p + 8 + ln].decode())
        p += 8 + ln
        (typ,) = struct.unpack_from("<I", b, p)
        p += 4
        if typ == T_STRING:
            (ln,) = struct.unpack_from("<Q", b, p)
            p += 8 + ln
        else:
            p += 4
    return nt, nkv, keys


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", type=Path, required=True)
    ap.add_argument("--arch", required=True)
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--alpha", type=float, default=32)
    ap.add_argument("--targets", default="mlp,attn")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    tens = targets(json.loads(a.config.read_text()), set(a.targets.split(",")))
    size = write(a.out, a.arch, a.rank, a.alpha, tens)
    nt, nkv, keys = read_back(a.out)
    assert nt == 2 * len(tens) and "adapter.type" in keys
    print(f"wrote {a.out} ({size / 1e6:.1f} MB, {nt} tensors, rank {a.rank}, arch {a.arch})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
