import json, sys, tempfile
from pathlib import Path
import torch
from safetensors.torch import save_file, load_file
OPS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(OPS / "pc"))
import merge_lora as M, lora_filter as F

def make_base(d: Path):
    torch.manual_seed(0)
    s1 = {"model.language_model.layers.0.self_attn.q_proj.weight": torch.randn(8, 6).to(torch.bfloat16),
          "model.language_model.layers.0.linear_attn.in_proj_qkv.weight": torch.randn(10, 6).to(torch.bfloat16)}
    s2 = {"model.language_model.layers.1.mlp.down_proj.weight": torch.randn(6, 12).to(torch.bfloat16),
          "mtp.layers.0.self_attn.q_proj.weight": torch.randn(8, 6).to(torch.bfloat16),
          "model.visual.blocks.0.attn.qkv.weight": torch.randn(9, 4).to(torch.bfloat16)}
    n1, n2 = "model.safetensors-00001-of-00002.safetensors", "model.safetensors-00002-of-00002.safetensors"
    save_file(s1, str(d / n1)); save_file(s2, str(d / n2))
    (d / "config.json").write_text("{}"); (d / "tokenizer.json").write_text("{}")
    (d / "model.safetensors.index.json").write_text(json.dumps({"weight_map": {**{k: n1 for k in s1}, **{k: n2 for k in s2}}}))
    return {**s1, **s2}

def make_adapter(d: Path, prefix: str, r=4, alpha=8, extra=None):
    torch.manual_seed(1)
    sd = {f"base_model.model.{prefix}layers.0.self_attn.q_proj.lora_A.weight": torch.randn(r, 6),
          f"base_model.model.{prefix}layers.0.self_attn.q_proj.lora_B.weight": torch.randn(8, r),
          f"base_model.model.{prefix}layers.1.mlp.down_proj.lora_A.weight": torch.randn(r, 12),
          f"base_model.model.{prefix}layers.1.mlp.down_proj.lora_B.weight": torch.randn(6, r),
          "base_model.model.mtp.layers.0.self_attn.q_proj.lora_A.weight": torch.randn(r, 6),
          "base_model.model.mtp.layers.0.self_attn.q_proj.lora_B.weight": torch.randn(8, r)}
    sd.update(extra or {})
    d.mkdir(parents=True, exist_ok=True)
    save_file(sd, str(d / "adapter_model.safetensors"))
    (d / "adapter_config.json").write_text(json.dumps({"r": r, "lora_alpha": alpha, "use_rslora": False, "use_dora": False}))
    return sd

def check_merge(prefix):
    with tempfile.TemporaryDirectory() as t:
        t = Path(t); base = t / "base"; base.mkdir()
        b = make_base(base); a = make_adapter(t / "ad", prefix)
        rep = M.merge(base, t / "ad", t / "out")
        assert rep["merged_modules"] == 2 and rep["skipped_modules"] == 1, rep
        out = {**load_file(str(t / "out" / "model.safetensors-00001-of-00002.safetensors")), **load_file(str(t / "out" / "model.safetensors-00002-of-00002.safetensors"))}
        assert set(out) == set(b), "merged checkpoint keeps the base key set"
        k = "model.language_model.layers.0.self_attn.q_proj.weight"
        A = a[f"base_model.model.{prefix}layers.0.self_attn.q_proj.lora_A.weight"]; B = a[f"base_model.model.{prefix}layers.0.self_attn.q_proj.lora_B.weight"]
        want = (b[k].float() + 2.0 * (B @ A)).to(torch.bfloat16)
        assert torch.equal(out[k], want), "W + (alpha/r) B@A"
        assert torch.equal(out["model.language_model.layers.0.linear_attn.in_proj_qkv.weight"], b["model.language_model.layers.0.linear_attn.in_proj_qkv.weight"]), "untargeted weights unchanged"
        assert torch.equal(out["mtp.layers.0.self_attn.q_proj.weight"], b["mtp.layers.0.self_attn.q_proj.weight"]), "mtp skipped"
        assert (t / "out" / "tokenizer.json").exists() and (t / "out" / "model.safetensors.index.json").exists()

def test_merge_causal_lm_naming(): check_merge("model.")
def test_merge_conditional_naming(): check_merge("model.language_model.")

def test_merge_rejects_dora_and_missing():
    with tempfile.TemporaryDirectory() as t:
        t = Path(t); base = t / "base"; base.mkdir(); make_base(base)
        make_adapter(t / "ad", "model.")
        c = json.loads((t / "ad" / "adapter_config.json").read_text()); c["use_dora"] = True
        (t / "ad" / "adapter_config.json").write_text(json.dumps(c))
        assert M.main(["--base", str(base), "--adapter", str(t / "ad"), "--out", str(t / "o")]) == 2
        make_adapter(t / "ad2", "model.", extra={"base_model.model.model.layers.5.self_attn.q_proj.lora_A.weight": torch.randn(4, 6),
                                                  "base_model.model.model.layers.5.self_attn.q_proj.lora_B.weight": torch.randn(8, 4)})
        assert M.main(["--base", str(base), "--adapter", str(t / "ad2"), "--out", str(t / "o2")]) == 3

def test_rslora_scale():
    assert abs(M.scale_of({"r": 16, "lora_alpha": 32}) - 2.0) < 1e-9
    assert abs(M.scale_of({"r": 16, "lora_alpha": 32, "use_rslora": True}) - 8.0) < 1e-9

def test_filter_drops_mtp_and_visual_only():
    assert F.keep("base_model.model.model.language_model.layers.3.self_attn.q_proj.lora_A.weight")
    assert F.keep("base_model.model.model.layers.3.mlp.up_proj.lora_B.weight")
    assert not F.keep("base_model.model.mtp.layers.0.self_attn.q_proj.lora_A.weight")
    assert not F.keep("base_model.model.model.visual.blocks.0.attn.qkv.lora_A.weight")
    with tempfile.TemporaryDirectory() as t:
        t = Path(t); make_adapter(t / "ad", "model.language_model.")
        r = F.run(t / "ad", t / "out")
        assert r == {"kept": 4, "dropped": 2}, r
        assert (t / "out" / "adapter_config.json").exists()

if __name__ == "__main__":
    n = 0
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f(); n += 1; print("ok", k)
    print(f"{n} passed")
