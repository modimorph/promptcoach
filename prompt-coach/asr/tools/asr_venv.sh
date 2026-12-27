set -e
cd ~
[ -d ~/asr ] || python3 -m venv ~/asr
~/asr/bin/pip install -q --upgrade pip
~/asr/bin/pip install torch==2.15.0 transformers==5.23.0 peft==0.22.0 trl==1.18.2 accelerate==1.16.0 datasets==5.2.0 jiwer==4.0.0 soundfile==0.14.0 phonemizer==3.6.0 librosa==1.0.1 numpy scipy 2>&1 | tail -5
~/asr/bin/python - <<'PY'
import torch,transformers,peft,trl,accelerate,datasets,jiwer,soundfile,phonemizer,librosa
print('torch',torch.__version__,torch.cuda.is_available(),'tf',transformers.__version__,'peft',peft.__version__,'trl',trl.__version__,'jiwer',jiwer.__version__,'sf',soundfile.__version__,'phonemizer',phonemizer.__version__)
from transformers import Qwen3ASRForConditionalGeneration, Qwen3ASRProcessor
print('Qwen3ASR class ok')
from phonemizer.backend import EspeakBackend
print(EspeakBackend('en-us').phonemize(['dictation']))
PY
echo DONE
