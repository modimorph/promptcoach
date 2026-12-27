import json
import struct
from pathlib import Path

NP = {"F32": "float32", "F16": "float16", "U32": "uint32", "I32": "int32", "U8": "uint8", "I64": "int64", "BF16": "uint16"}
SIZE = {"F32": 4, "F16": 2, "BF16": 2, "U32": 4, "I32": 4, "U8": 1, "I64": 8}


class Reader:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        with open(self.path, "rb") as f:
            n = struct.unpack("<Q", f.read(8))[0]
            self.header = json.loads(f.read(n))
        self.base = 8 + n
        self.meta = self.header.pop("__metadata__", None)

    def keys(self):
        return list(self.header)

    def raw(self, k: str) -> bytes:
        s, e = self.header[k]["data_offsets"]
        with open(self.path, "rb") as f:
            f.seek(self.base + s)
            return f.read(e - s)

    def numpy(self, k: str):
        import numpy as np
        h = self.header[k]
        a = np.frombuffer(self.raw(k), dtype=NP[h["dtype"]]).reshape(h["shape"])
        if h["dtype"] == "BF16":
            a = (a.astype(np.uint32) << 16).view(np.float32)
        return a


def bf16_bytes(a) -> bytes:
    import numpy as np
    u = np.ascontiguousarray(a, dtype=np.float32).view(np.uint32)
    r = ((u >> 16) & 1) + 0x7FFF
    return ((u + r) >> 16).astype(np.uint16).tobytes()


def write(out: Path | str, src: Reader, replace: dict[str, tuple[str, list, bytes]], meta: dict | None = None,
          chunk: int = 64 << 20) -> None:
    header, off, order = {}, 0, src.keys()
    order = sorted(order, key=lambda k: src.header[k]["data_offsets"][0])
    for k in order:
        if k in replace:
            dt, shape, b = replace[k]; n = len(b)
        else:
            dt, shape = src.header[k]["dtype"], src.header[k]["shape"]
            s, e = src.header[k]["data_offsets"]; n = e - s
        header[k] = {"dtype": dt, "shape": shape, "data_offsets": [off, off + n]}
        off += n
    if meta or src.meta:
        header["__metadata__"] = meta or src.meta
    hb = json.dumps(header, separators=(",", ":")).encode()
    hb += b" " * ((8 - len(hb) % 8) % 8)
    tmp = Path(str(out) + ".tmp")
    with open(tmp, "wb") as f, open(src.path, "rb") as fin:
        f.write(struct.pack("<Q", len(hb))); f.write(hb)
        for k in order:
            if k in replace:
                f.write(replace[k][2])
            else:
                s, e = src.header[k]["data_offsets"]
                fin.seek(src.base + s)
                left = e - s
                while left:
                    b = fin.read(min(chunk, left)); f.write(b); left -= len(b)
    tmp.replace(out)
