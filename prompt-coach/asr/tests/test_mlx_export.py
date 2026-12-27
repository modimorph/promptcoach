import os
import subprocess
from pathlib import Path

import pytest

PY = Path.home() / ".local/share/uv/tools/mlx-audio/bin/python"


@pytest.mark.skipif(not PY.exists(), reason="mlx-audio tool python not installed")
def test_export_merge_and_sketch():
    r = subprocess.run([str(PY), str(Path(__file__).with_name("mlx_export_check.py"))], capture_output=True, text=True, timeout=300)
    print(r.stdout, r.stderr[-2000:])
    assert r.returncode == 0 and "ALL PASS" in r.stdout
