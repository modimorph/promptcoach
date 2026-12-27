#!/usr/bin/env python3
import sys, glob, os
p = glob.glob(os.path.expanduser("~/.local/share/uv/tools/mlx-audio/lib/python3*/site-packages/mlx_audio/server.py"))[0]
s = open(p).read()
MARK = "# prompt-coach: context->system_prompt"
anchor = "            signature = inspect.signature(stt_model.generate)\n            gen_kwargs = {\n"
patch = ("            signature = inspect.signature(stt_model.generate)\n"
         f"            {MARK}\n"
         "            _ctx = gen_kwargs.get(\"context\") or gen_kwargs.get(\"prompt\")\n"
         "            if _ctx and \"system_prompt\" in signature.parameters:\n"
         "                gen_kwargs.setdefault(\"system_prompt\", _ctx)\n"
         "            gen_kwargs = {\n")
if "--revert" in sys.argv:
    if MARK in s: s = s.replace(patch, anchor); open(p, "w").write(s); print("reverted")
    else: print("not patched")
elif MARK in s: print("already patched")
else:
    assert s.count(anchor) == 1, "anchor not found: mlx-audio changed"
    open(p, "w").write(s.replace(anchor, patch)); print("patched", p)
