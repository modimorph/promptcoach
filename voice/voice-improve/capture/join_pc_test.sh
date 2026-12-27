cd /mnt/c/cluster/voice-improve/capture
mkdir -p /tmp/vi_inbox
~/tts/bin/python - <<'PY' 2>&1 | grep -v -i "warn\|backend"
import json, time, sys
sys.path.insert(0, ".")
from vi_client import CAP
ep = time.time()
rows = [{"type": "session"}] + [{"type": "utt", "id": i, "spoken": f"sp {i}", "fallback": "", "epoch_asr_final": ep + i} for i in range(5)]
open("/tmp/vi_inbox/telemetry-TJ.jsonl", "w").write("\n".join(json.dumps(r) for r in rows))
for i in range(5):
    CAP.event("rw", f"TJ-{i}", input="a", output=f"sp {i}", t_epoch=ep + i, src="test")
    CAP.event("tts", f"TJ-{i}", text=f"sp {i}", src="test")
time.sleep(2)
PY
VI_INBOX=/tmp/vi_inbox ~/tts/bin/python join.py --stats 2>&1 | grep -v -i "warn\|backend"
~/tts/bin/python purge.py --dry-run
ls -la ~/vi/capture/utt ~/vi/capture/inbox_sealed | head; ls /tmp/vi_inbox
echo "TJ-1" > /tmp/u.txt; ~/tts/bin/python lineage.py add --kind test --id t1 --utts /tmp/u.txt; ~/tts/bin/python lineage.py holding --utts /tmp/u.txt
rm -rf ~/vi/capture/raw/* ~/vi/capture/utt ~/vi/capture/inbox_sealed ~/vi/capture/lineage.jsonl ~/vi/capture/purge_report.jsonl /tmp/vi_inbox /tmp/u.txt
ls -A ~/vi/capture
