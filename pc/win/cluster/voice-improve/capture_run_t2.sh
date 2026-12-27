cd /mnt/c/cluster/voice-improve/capture/tests
~/tts/bin/python - <<'P' 2>&1 | grep -v -i warn
import pathlib,tempfile,sys,types
sys.modules['pytest']=types.ModuleType('pytest'); sys.modules['pytest'].raises=None
import test_v4_review as t
for f in (t.test_privacy_text_only_after_verified_audio, t.test_utt_and_rid_cannot_escape_store):
    f(pathlib.Path(tempfile.mkdtemp())); print("PASS", f.__name__)
P
curl -s http://127.0.0.1:18791/health
