~/asr/bin/python - <<'PY'
import importlib.metadata as m, torch
print({p:m.version(p) for p in ['torch','transformers','peft','trl','accelerate','datasets','jiwer','soundfile','phonemizer','librosa']}, 'cuda', torch.cuda.is_available())
from transformers import Qwen3ASRForConditionalGeneration, Qwen3ASRProcessor
print('Qwen3ASR class ok')
from phonemizer.backend import EspeakBackend
print(EspeakBackend('en-us').phonemize(['dictation']))
import jiwer; print('wer', jiwer.wer('a b c','a x c'))
PY
echo VERIFY-DONE
