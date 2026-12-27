import hashlib
import json

import pytest

from eval import final as F
from eval import gate as G


def tts_scores():
    clips = {f"c{i}": 0.6 for i in range(10)}
    champ = {"sim2_clips": clips, "sim2_mean": 0.6, "tts_wer": 0.05, "first_audio_p90_ms": 100}
    chall = {**champ, "sim2_clips": {k: v + 0.01 for k, v in clips.items()}, "sim2_mean": 0.61,
             "picks": {"k": 16, "n": 20}}
    return {"champion": champ, "challenger": chall}


def _locked(tmp_path):
    d = tmp_path / "locked"
    d.mkdir()
    raw = json.dumps({"L-TTS": {"ids": ["t1"], "sha256": {"t1": "00"}}}).encode()
    (d / "MANIFEST.json").write_bytes(raw)
    return d, hashlib.sha256(raw).hexdigest()


def test_final_runs_once_then_refuses(tmp_path):
    d, sha = _locked(tmp_path)
    used = tmp_path / "locked_used.json"
    calls = []

    def scorer(manifest, locked_dir):
        calls.append(sorted(manifest))
        return {"tts": tts_scores()}
    rec = F.run(scorer, sha, {"tts": {"gaps": {}}}, locked_dir=d, used_path=used)
    assert rec["status"] == "done" and rec["results"]["tts"]["decision"] == "promote"
    assert json.loads(used.read_text())["status"] == "done"
    with pytest.raises(F.AlreadyUsedError):
        F.run(scorer, sha, {"tts": {"gaps": {}}}, locked_dir=d, used_path=used)
    assert len(calls) == 1


def test_final_claims_before_reading_and_mismatch_still_counts(tmp_path):
    d, sha = _locked(tmp_path)
    used = tmp_path / "locked_used.json"
    with pytest.raises(F.ManifestMismatchError):
        F.run(lambda m, p: {}, "f" * 64, locked_dir=d, used_path=used)
    rec = json.loads(used.read_text())
    assert rec["status"] == "aborted" and "ManifestMismatchError" in rec["error"]
    with pytest.raises(F.AlreadyUsedError):
        F.run(lambda m, p: {}, sha, locked_dir=d, used_path=used)


def test_final_cli_refuses_second_run(tmp_path, monkeypatch):
    d, sha = _locked(tmp_path)
    used = tmp_path / "locked_used.json"
    used.write_text("{}")
    monkeypatch.setattr(F, "USED_PATH", used)
    monkeypatch.setattr(G, "LOCKED_DIRS", [d])
    assert F.main(["--scorer", "json:loads", "--manifest-sha", sha, "--aa", str(tmp_path / "none.json")]) == 2
