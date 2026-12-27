import json, sys, shutil, mlx.core as mx, mlx.nn as nn
from mlx.utils import tree_flatten
from mlx_lm.utils import _get_classes
D, P = sys.argv[1], sys.argv[2]
cfg = json.load(open(D + "/config.json"))
cls, args = _get_classes(cfg)
m = cls(args.from_dict(cfg))
nn.quantize(m, group_size=64, bits=4)
mx.eval(m.parameters())
mx.save_safetensors(P + "/model.safetensors", dict(tree_flatten(m.parameters())))
for f in ["config.json", "tokenizer.json", "tokenizer_config.json", "vocab.json", "chat_template.jinja"]:
    shutil.copy(D + "/" + f, P + "/" + f)
print("ok")
