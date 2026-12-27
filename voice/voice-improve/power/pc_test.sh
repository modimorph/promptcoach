#!/bin/bash
ROOT=/mnt/c/cluster/voice-improve
FLAG="$ROOT/state/POWERTEST"
exec >>"${1:-$ROOT/logs/power-test.log}" 2>&1
echo "wsl user $(id -un); $(python3 -V 2>&1)"
TB="$ROOT/state/tg.token.test.dpapi"
if [ -f "$TB" ]; then
  python3 - "$ROOT/power" <<'PY'
import sys; sys.path.insert(0, sys.argv[1]); import tg_send as T
from pathlib import Path
T.DPAPI_BLOB_WIN = r"C:\cluster\voice-improve\state\tg.token.test.dpapi"; T.DPAPI_BLOB_WSL = Path("/mnt/c/cluster/voice-improve/state/tg.token.test.dpapi")
v, src = T._dpapi_token()
print("DPAPI read from WSL under S4U (dummy blob):", "PASS" if v == "dummy-not-a-token" else "FAIL (" + src + ")")
PY
  rm -f "$TB"
fi
python3 "$ROOT/power/tg_send.py" --check
echo "--- dry run A: real clock, real state (no overrun)"
python3 "$ROOT/power/after_run.py" --dry-run
echo "--- dry run B: fake 00:30 and fake overrun (all checks evaluated)"
python3 "$ROOT/power/after_run.py" --dry-run --fake-now 00:30 --fake-overrun
if [ -f "$FLAG" ] && grep -qx supervised "$FLAG"; then
  rm -f "$FLAG"
  echo "--- SUPERVISED: real shutdown.exe /s /t 600 from this S4U task. Cancel: shutdown /a"
  VI_SUPERVISED_CONFIRM=SHUTDOWN python3 "$ROOT/power/after_run.py" --supervised
  echo "supervised rc=$?"
  exit 0
fi
if [ -f "$FLAG" ] && grep -q tg "$FLAG"; then
  echo "--- telegram test"
  python3 "$ROOT/power/tg_send.py" "voice-improve test, no action"
fi
rm -f "$FLAG"
