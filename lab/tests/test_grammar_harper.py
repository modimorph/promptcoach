import shutil

import pytest

from coachlab import grammar as GR

pytestmark = pytest.mark.skipif(shutil.which("harper-cli") is None, reason="harper-cli not installed")


def test_harper_counts_errors_and_masks_code():
    h = GR.make({"grammar": {"backend": "harper"}})
    assert isinstance(h, GR.Harper)
    bad = h.count("I has a dog and he go home. Teh cat sat on the the mat.")
    assert bad is not None and bad >= 2
    assert h.count("The cat sat on the mat.") == 0
    assert h.count("Run `Teh teh teh the the` now") == 0


def test_harper_missing_exe_returns_none():
    assert GR.Harper(exe="/nonexistent/harper-cli").count("hello") is None
