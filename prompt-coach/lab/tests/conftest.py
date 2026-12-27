import copy
import sys
from pathlib import Path

import pytest

LAB = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(LAB))

from coachlab import config as C  # noqa: E402


@pytest.fixture
def cfg(tmp_path):
    c = copy.deepcopy(C.load(LAB / "config.toml"))
    c["paths"]["data_dir"] = str(tmp_path / "data")
    c["paths"]["state_dir"] = str(tmp_path / "state")
    c["paths"]["events_dir"] = str(tmp_path / "events")
    c["paths"]["transcripts_glob"] = str(tmp_path / "projects" / "**" / "*.jsonl")
    c["grammar"]["backend"] = "none"
    c["guard"]["reservations_dir"] = str(tmp_path / "reservations")
    return c
