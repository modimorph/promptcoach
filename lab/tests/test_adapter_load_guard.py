import json

import pytest

from coachlab import evalrun as EV
from coachlab import train as TR
from coachlab.ledger import Ledger

FILE = ["base_model.model.model.language_model.layers.0.mlp.gate_proj.lora_A.weight",
        "base_model.model.model.language_model.layers.0.mlp.gate_proj.lora_B.weight"]
VLM_LIVE = ["base_model.model.model.language_model.layers.0.mlp.gate_proj.base_layer.weight",
            "base_model.model.model.language_model.layers.0.mlp.gate_proj.lora_A.chall.weight",
            "base_model.model.model.language_model.layers.0.mlp.gate_proj.lora_B.chall.weight"]
CAUSAL_LIVE = ["base_model.model.model.layers.0.mlp.gate_proj.base_layer.weight",
               "base_model.model.model.layers.0.mlp.gate_proj.lora_A.chall.weight",
               "base_model.model.model.layers.0.mlp.gate_proj.lora_B.chall.weight"]


def test_matching_layout_loads_every_key():
    d = EV.adapter_key_diff(FILE, VLM_LIVE, "chall")
    assert d == {"file": 2, "loaded": 2, "missing": [], "unexpected": []}
    EV.require_keys_loaded(d, "chall")


def test_wrong_layout_is_fatal():
    d = EV.adapter_key_diff(FILE, CAUSAL_LIVE, "chall")
    assert len(d["missing"]) == 2 and len(d["unexpected"]) == 2 and d["loaded"] == 0
    with pytest.raises(EV.AdapterLoadError, match="2 missing, 2 unexpected"):
        EV.require_keys_loaded(d, "chall")


def test_other_adapter_slots_do_not_count():
    live = VLM_LIVE + [k.replace(".chall.", ".champ.") for k in VLM_LIVE[1:]]
    assert EV.adapter_key_diff(FILE, live, "chall")["missing"] == []


def test_empty_adapter_is_fatal():
    with pytest.raises(EV.AdapterLoadError):
        EV.require_keys_loaded(EV.adapter_key_diff([], VLM_LIVE, "chall"), "chall")


def test_identical_outputs_refuse_the_gate():
    with pytest.raises(EV.AdapterLoadError, match="identical on 3/3"):
        EV.require_outputs_differ(["a", "b", "c"], ["a", "b", "c"])
    assert EV.require_outputs_differ(["a", "b", "c"], ["a", "x", "c"]) == 1


def test_run_refuses_and_writes_nothing_when_challenger_equals_base(tmp_path, monkeypatch):
    closed = []

    class SameGen:
        def __init__(self, base, adapters): pass
        def generate(self, who, inputs, system, check=None, **kw): return ["same"] * len(inputs)
        def close(self): closed.append(1)
    monkeypatch.setattr(EV, "Gen", SameGen)
    out = tmp_path / "o.json"
    with pytest.raises(EV.AdapterLoadError):
        EV.run("b", None, "/a", [{"input": "i"}, {"input": "j"}], [], out)
    assert not out.exists() and closed == [1]


def test_run_frees_gpu_before_returning(tmp_path, monkeypatch):
    closed = []

    class DiffGen:
        def __init__(self, base, adapters): pass
        def generate(self, who, inputs, system, check=None, **kw): return [who + x for x in inputs]
        def close(self): closed.append(1)
    monkeypatch.setattr(EV, "Gen", DiffGen)
    r = EV.run("b", None, "/a", [{"input": "i"}], [], tmp_path / "o.json")
    assert closed == [1] and r["chall_differs"] == 1


def test_model_class_follows_the_checkpoint():
    assert TR.model_class_name({"architectures": ["Qwen3_5ForConditionalGeneration"]}) == "Qwen3_5ForConditionalGeneration"
    assert TR.model_class_name({}) == "AutoModelForCausalLM"


def test_void_lets_the_period_be_decided_again(tmp_path):
    L = Ledger(tmp_path)
    L.record("p1", "sft", {"id": "lora-p1-sft-aaaaaa"}, "reject", {}, ["quality"])
    assert L.decided("p1")["id"] == "p1-sft-aaaaaa" and len(L.open_reminders()) == 1
    L.void(["p1-sft-aaaaaa"], "eval bug")
    assert L.decided("p1") is None and L.open_reminders() == []
    L.record("p1", "sft", {"id": "lora-p1-sft-aaaaaa"}, "reject", {}, ["quality"])
    assert L.decided("p1")["decision"] == "reject" and len(L.open_reminders()) == 1
