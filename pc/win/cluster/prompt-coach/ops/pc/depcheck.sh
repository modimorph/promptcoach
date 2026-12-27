source ~/ft/bin/activate
python - <<'PY'
import importlib.metadata as md
for d in ["scikit-learn","scipy","Pillow","tqdm","typing_extensions","transformers","huggingface-hub","torch","sentencepiece","protobuf","tiktoken"]:
    try: print(d, md.version(d))
    except Exception: print(d, "MISSING")
PY
python -c "import sys; print(sys.version)"; pip --version
