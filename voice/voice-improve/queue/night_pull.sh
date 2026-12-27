#!/bin/bash
P="/Users/user/control-room/logs/voice-training-fix-20261123-progress.md"
R="/Users/user/control-room/logs/report-voice-training-20261124.auto.md"
T=$(mktemp); ok=""
for i in 1 2 3; do
  if scp -q -o ConnectTimeout=20 "pc:C:/cluster/voice-improve/logs/night-20261123.stages.log" "$T" 2>/dev/null; then ok=1; break; fi
  if ssh -o ConnectTimeout=20 pc 'Get-Content C:\cluster\voice-improve\logs\night-20261123.stages.log' > "$T" 2>/dev/null && [ -s "$T" ]; then ok=1; break; fi
  sleep 15
done
[ -z "$ok" ] && { echo "pull failed 3x: PC unreachable (rebooting or offline?). Try: ssh pc hostname"; rm -f "$T"; exit 1; }
tr -d '\r' < "$T" | while IFS= read -r l; do [ -n "$l" ] && ! grep -qxF "$l" "$P" && echo "$l" >> "$P"; done
rm -f "$T"
scp -q -o ConnectTimeout=20 "pc:C:/cluster/voice-improve/reports/report-voice-training-20261124.md" "$R" 2>/dev/null && echo "report copied: $R"
grep '^STAGE|' "$P" | tail -12
ssh -o ConnectTimeout=20 pc "(Get-Content C:\\cluster\\voice-improve\\state\\tts\\20261123\\ckpt\\train.log -Tail 1)" 2>/dev/null | tr -d '\r' | sed 's/^/TTS trainer: /'
