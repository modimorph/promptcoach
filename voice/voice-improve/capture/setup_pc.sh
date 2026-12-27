mkdir -p ~/vi/capture/{raw,keep,inbox} ~/.vi; chmod 700 ~/vi ~/vi/capture ~/vi/capture/* ~/.vi
~/tts/bin/python - <<'PY'
import sys; sys.path.insert(0, "/mnt/c/cluster/voice-improve/capture")
from vi_crypto import load_key
k = load_key(create=True); print("key ok", len(k))
PY
ls -ld ~/.vi ~/.vi/capture.key ~/vi/capture; stat -c '%a %n' ~/.vi/capture.key
