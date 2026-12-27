out=/mnt/c/cluster/voice-improve/logs/s4u_test.log
~/tts/bin/python - >> $out 2>&1 <<'PY'
import sys, glob, io, time
sys.path.insert(0, "/mnt/c/cluster/voice-improve/capture")
import soundfile as sf
from vi_crypto import Box
b = Box()
f = sorted(glob.glob("/home/user/vi/capture/raw/*/asr/v4tC-h*.flac.vi"))[0]
a, sr = sf.read(io.BytesIO(b.read_file(f)))
rows = b.read_jsonl(sorted(glob.glob("/home/user/vi/capture/raw/*/rw.jsonl.vi"))[-1])
b.append_jsonl("/home/user/vi/capture/raw/s4u_write_test.vi", {"x": 1})
print(time.strftime("%F %T"), "S4U READ OK samples", len(a), "sr", sr, "rw_rows", len(rows), "write ok")
PY
