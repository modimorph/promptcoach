source ~/ft/bin/activate; cd ~/coach/llama.cpp-src
python convert_hf_to_gguf.py --help >/dev/null 2>/tmp/c1.err && echo CONV_HF_HELP=ok || { echo CONV_HF_HELP=fail; tail -3 /tmp/c1.err; }
python convert_lora_to_gguf.py --help >/dev/null 2>/tmp/c2.err && echo CONV_LORA_HELP=ok || { echo CONV_LORA_HELP=fail; tail -3 /tmp/c2.err; }
