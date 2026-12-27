#!/bin/bash
set -u
IP=${1:?wifi6 ip}
ROOT=/mnt/c/cluster/prompt-coach; S=$ROOT/stage; mkdir -p "$S/wheels" "$S/json"
CURL=/mnt/c/Windows/System32/curl.exe
wget_b() {
  "$CURL" -fsSL -C - --retry 5 --retry-all-errors --connect-timeout 20 --interface "$IP" -o "$(wslpath -w "$2.part")" "$1" && mv -f "$2.part" "$2"; }
source "$HOME/ft/bin/activate"
UV=$HOME/.local/bin/uv
rc=0
if python -c "import sentence_transformers, sklearn, yaml" 2>/dev/null; then echo "STAGE_WHEELS=cached"
else
  fetch_wheel() {
    local p=$1 u f
    wget_b "https://pypi.org/pypi/$p/json" "$S/json/$p.json" || { echo "STAGE_ERROR pypi json $p"; return 1; }
    u=$(python - "$S/json/$p.json" <<'PY2'
import json, sys
j = json.load(open(sys.argv[1])); files = j["urls"]
def ok(f):
    n = f["filename"]
    if not n.endswith(".whl"): return False
    if n.endswith("py3-none-any.whl"): return True
    return "cp313-cp313" in n and "x86_64" in n and "manylinux" in n and "musl" not in n
c = [f["url"] for f in files if ok(f)]
print(c[0] if c else "")
PY2
)
    [ -n "$u" ] || { echo "STAGE_ERROR no wheel for $p"; return 1; }
    f=$S/wheels/$(basename "$u"); [ -s "$f" ] || wget_b "$u" "$f" || { echo "STAGE_ERROR wheel $p"; return 1; }
    echo "STAGE_WHEEL $(basename "$f")"; }
  for p in sentence-transformers scikit-learn scipy joblib threadpoolctl pyyaml; do ls "$S/wheels" | grep -qi "^${p//-/_}-" || fetch_wheel "$p"; done
  for i in $(seq 1 15); do
    out=$("$UV" pip install --python "$HOME/ft/bin/python" --no-index --find-links "$S/wheels" sentence-transformers scikit-learn pyyaml 2>&1); echo "$out" | tail -4
    miss=$(echo "$out" | grep -oE 'Because [A-Za-z0-9_.-]+ was not found' | head -1 | awk '{print $2}')
    [ -z "$miss" ] && break
    fetch_wheel "$miss" || break
  done
  python -c "import sentence_transformers as s, sklearn, yaml, transformers, torch; print('STAGE_WHEELS=ok st', s.__version__, 'tf', transformers.__version__, 'torch', torch.__version__)" || { echo "STAGE_ERROR wheels import"; rc=1; }
fi
SHA=5aeac37a35b44fde4bdffaec9159f2fcb253b622; D=$HOME/coach/llama.cpp-src
if [ -f "$D/convert_lora_to_gguf.py" ] && [ -f "$D/conversion/qwen.py" ]; then echo "STAGE_CONVERTER=cached"
else
  T=$S/llama.cpp-$SHA.tar.gz
  [ -s "$T" ] || wget_b "https://codeload.github.com/ggml-org/llama.cpp/tar.gz/$SHA" "$T" || { echo "STAGE_ERROR converter tarball"; rc=1; }
  if [ -s "$T" ]; then
    rm -rf "$D"; mkdir -p "$D"
    tar -xzf "$T" -C "$D" --strip-components=1 "llama.cpp-$SHA/convert_hf_to_gguf.py" "llama.cpp-$SHA/convert_lora_to_gguf.py" "llama.cpp-$SHA/conversion" "llama.cpp-$SHA/gguf-py" \
      && grep -q Qwen3_5ForConditionalGeneration "$D/conversion/qwen.py" && echo "STAGE_CONVERTER=$D" || { echo "STAGE_ERROR converter extract/qwen35"; rc=1; }
  fi
fi
for repo in sentence-transformers/all-MiniLM-L6-v2 cross-encoder/nli-deberta-v3-base; do
  C=$HOME/.cache/huggingface/hub/models--${repo//\//--}
  if [ -s "$C/refs/main" ] && [ -f "$C/snapshots/$(cat "$C/refs/main")/config.json" ]; then echo "STAGE_SCORER $repo cached"; continue; fi
  J=$S/json/$(echo "$repo" | tr / _).json
  wget_b "https://huggingface.co/api/models/$repo/tree/main?recursive=true" "$J.tree" && wget_b "https://huggingface.co/api/models/$repo" "$J" || { echo "STAGE_ERROR hf api $repo"; rc=1; continue; }
  sha=$(python -c "import json,sys; print(json.load(open(sys.argv[1]))['sha'])" "$J")
  files=$(python - "$J.tree" <<'PY'
import json, sys
t = [x["path"] for x in json.load(open(sys.argv[1])) if x["type"] == "file"]
has_st = any(p.endswith("model.safetensors") and "/" not in p for p in t)
skip = ("onnx/", "openvino/", "tf_model", "flax_model", "rust_model", ".msgpack", ".h5", ".onnx", "coreml/", ".git", "README", "train_script", "data_config")
for p in t:
    if any(s in p for s in skip): continue
    if has_st and p.endswith("pytorch_model.bin"): continue
    print(p)
PY
)
  mkdir -p "$C/snapshots/$sha" "$C/refs"; ok=1
  for f in $files; do mkdir -p "$(dirname "$C/snapshots/$sha/$f")"; [ -s "$C/snapshots/$sha/$f" ] || wget_b "https://huggingface.co/$repo/resolve/$sha/$f" "$C/snapshots/$sha/$f" || { ok=0; echo "STAGE_ERROR $repo $f"; }; done
  [ $ok = 1 ] && printf '%s' "$sha" > "$C/refs/main" && echo "STAGE_SCORER $repo $sha $(du -sh "$C" | cut -f1)" || rc=1
done
HF_HUB_OFFLINE=1 timeout 600 python - <<'PY' && echo "STAGE_SCORERS_LOAD=ok" || { echo "STAGE_ERROR scorers load offline"; rc=1; }
from sentence_transformers import SentenceTransformer, CrossEncoder
e = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2", device="cpu"); print("emb dim", e.encode(["hi"]).shape)
n = CrossEncoder("cross-encoder/nli-deberta-v3-base", device="cpu"); print("nli", n.predict([("a cat", "an animal")]).shape)
PY
echo "STAGE_RC=$rc"; exit $rc
