import os
import subprocess
from pathlib import Path

import pytest

PY = Path.home() / ".local/share/uv/tools/mlx-audio/bin/python"


BASE = Path.home() / ".cache/huggingface/hub/models--mlx-community--Qwen3-ASR-1.7B-8bit/snapshots"


@pytest.mark.skipif(not PY.exists(), reason="mlx-audio tool python not installed")
@pytest.mark.skipif(not any(BASE.glob("*/model.safetensors")), reason="MLX base model mlx-community/Qwen3-ASR-1.7B-8bit not in the Hugging Face cache")
def test_export_merge_and_sketch():
    r = subprocess.run([str(PY), str(Path(__file__).with_name("mlx_export_check.py"))], capture_output=True, text=True, timeout=300)
    print(r.stdout, r.stderr[-2000:])
    assert r.returncode == 0 and "ALL PASS" in r.stdout
