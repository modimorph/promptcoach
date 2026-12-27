#!/bin/bash
set -u
C='C:\cluster\voice-improve\capture'
age=$(ssh pc "powershell -NoProfile -Command \"[int]((Get-Date) - (Get-Item C:\cluster\voice-improve\state\live.flag).LastWriteTime).TotalSeconds\"" | tr -d '\r')
h=$(date +%H)
echo "live.flag age ${age}s, hour ${h}"
if [ "${age:-0}" -lt 900 ]; then echo "GATE FAIL: live.flag is fresh (${age}s < 900)"; exit 2; fi
if pgrep -f "live/live.py|live/stream.py|bench/replay.py" >/dev/null; then echo "GATE FAIL: live/stream/replay running on the Mac"; exit 2; fi
if [ "$h" -ge 17 ] && [ "${FORCE_HOUR:-0}" != 1 ]; then echo "GATE FAIL: after 17:00"; exit 2; fi
if [ "${ROLLBACK:-0}" = 1 ]; then
  ssh pc "Copy-Item -Force $C\\collector.py.bak-20261122-early $C\\collector.py" || exit 1
else
  ssh pc "if (-not (Test-Path $C\\collector.py.bak-20261122-early)) { Copy-Item $C\\collector.py $C\\collector.py.bak-20261122-early }" || exit 1
  scp -q "$(dirname "$0")/collector.py" "pc:C:/cluster/voice-improve/capture/collector.py" || exit 1
fi
"$(dirname "$0")/pcwsl.sh" "$(dirname "$0")/restart_collector_v4b.sh" || exit 1
ssh pc "powershell -NoProfile -Command \"(Get-FileHash $C\\collector.py -Algorithm SHA256).Hash\"" | tr -d '\r'
shasum -a 256 "$(dirname "$0")/collector.py"
