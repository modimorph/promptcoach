#!/usr/bin/env python3
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

DROP = ("mtp.", "visual.")


def keep(key: str) -> bool:
    p = key[len("base_model.model."):] if key.startswith("base_model.model.") else key
    p = p.replace("model.language_model.", "model.", 1)
    if p.startswith("model."):
        p = p[len("model."):]
    return not p.startswith(DROP)


def run(src: Path, dst: Path) -> dict:
    from safetensors.torch import load_file, save_file
    dst.mkdir(parents=True, exist_ok=True)
    for f in src.iterdir():
        if f.is_file() and f.name != "adapter_model.safetensors":
            shutil.copy2(f, dst / f.name)
    sd = load_file(str(src / "adapter_model.safetensors"))
    kept = {k: v for k, v in sd.items() if keep(k)}
    save_file(kept, str(dst / "adapter_model.safetensors"), metadata={"format": "pt"})
    rep = {"kept": len(kept), "dropped": len(sd) - len(kept)}
    (dst / "filter_report.json").write_text(json.dumps(rep))
    return rep


if __name__ == "__main__":
    r = run(Path(sys.argv[1]), Path(sys.argv[2]))
    print(f"FILTER kept={r['kept']} dropped={r['dropped']}")
