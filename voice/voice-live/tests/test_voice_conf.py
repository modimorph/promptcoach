import sys, pathlib, pytest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "live"))
import live


def test_conf_is_owner_pocket_clone():
    assert live.read_voice_conf() .endswith("voice/owner_pocket_long.safetensors")


def test_conf_custom(tmp_path):
    f = tmp_path / "v.conf"
    f.write_text("# c\nvoice = /x/my_clone.safetensors  # cloned\n")
    assert live.read_voice_conf(f) == "/x/my_clone.safetensors"


def test_resolve_preset_and_missing(tmp_path):
    assert live.resolve_voice("alba").name == "alba.safetensors"
    with pytest.raises(SystemExit):
        live.resolve_voice("nope_voice")
    with pytest.raises(SystemExit):
        live.resolve_voice(str(tmp_path / "missing.wav"))
