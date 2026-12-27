import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
LAB = Path(__file__).resolve().parents[2] / "lab"


def wjsonl(p: Path, rows):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(json.dumps(r) + "\n" for r in rows))


@pytest.fixture
def root(tmp_path):
    (tmp_path / "data/audio").mkdir(parents=True)
    (tmp_path / "asr").mkdir()
    (tmp_path / "lab").symlink_to(LAB)
    return tmp_path


def fake_audio(root: Path, ref: str) -> Path:
    p = root / "data" / ref
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"OggS" + b"\0" * 100)
    return p
