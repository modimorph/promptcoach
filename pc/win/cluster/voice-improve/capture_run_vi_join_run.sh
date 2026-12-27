cd /mnt/c/cluster/voice-improve/capture
~/tts/bin/python join.py --date 2026-11-22 --stats 2>&1 | grep -v -i "warn\|backend"
du -sb ~/vi/capture/raw/2026-11-22 | cut -f1 | xargs -I{} echo "raw bytes for 2026-11-22: {}"
cat ~/vi/capture/raw/2026-11-22/counts.json 2>/dev/null; echo
