~/asr/bin/python -m py_compile /mnt/c/cluster/voice-live/staged-v4/asr_server.py && echo asr_server compiles
~/tts/bin/python -m py_compile /mnt/c/cluster/voice-live/staged-v4/vl_tts_server.py && echo tts_server compiles
cd /mnt/c/cluster/voice-live/staged-v4 && ~/asr/bin/python -c "
import asr_server; print('asr import ok, CAP =', type(asr_server.CAP).__name__)"
