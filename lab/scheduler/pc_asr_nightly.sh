#!/bin/bash
set -u
ROOT=/mnt/c/cluster/prompt-coach
export COACH_OVERLAY=$ROOT/lab/config.pc.toml
export COACH_ADAPTER_DIR=$HOME/coach/adapters
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1
STATE=$ROOT/state
mkdir -p "$ROOT/logs"
LOG="$ROOT/logs/asr-nightly-$(date +%F).log"
say() { echo "$(date '+%F %T %z') $*" >>"$LOG"; }
hm() { echo $((10#$(date +%H) * 60 + 10#$(date +%M))); }

if [ "$(date +%F)" \< "2026-11-21" ] || [ -f "$ROOT/asr/skip-$(date +%F)" ] || grep -qx "$(date +%F)" "$ROOT/lab/skip-dates.txt" 2>/dev/null; then say "skip: no ASR job tonight (start date 2026-11-21 or skip file)"; exit 0; fi
if [ "${ASR_FORCE_WINDOW:-0}" != "1" ]; then
  HM=$(hm)
  if [ "$HM" -lt 1285 ] || [ "$HM" -ge 1430 ]; then say "outside 21:25-23:50: skipped"; exit 0; fi
fi

PY=""
for c in "$HOME/asr/bin/python" "$HOME/ft/bin/python"; do
  if [ -x "$c" ] && "$c" -c "import torch, transformers" 2>/dev/null; then PY="$c"; break; fi
done
[ -n "$PY" ] || { say "no venv with torch + transformers"; exit 1; }
say "== start, python $PY"

if ! (cd "$ROOT/asr" 2>/dev/null && "$PY" -c "import importlib.util,sys; sys.exit(0 if importlib.util.find_spec('asrlab.nightly') else 1)" 2>/dev/null); then
  say "skip: asrlab.nightly missing (not pushed or not written yet)"; exit 0
fi

rewriter_running() {
  local lk pid age
  for lk in "$STATE"/runs/*/lock; do
    [ -f "$lk" ] || continue
    pid=$(cat "$lk" 2>/dev/null); age=$(( $(date +%s) - $(stat -c %Y "$lk") ))
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null && [ "$age" -lt 21600 ]; then return 0; fi
  done
  return 1
}
while rewriter_running; do
  if [ "${ASR_FORCE_WINDOW:-0}" != "1" ] && [ "$(hm)" -ge 1410 ]; then say "skip: rewriter still running"; exit 0; fi
  say "rewriter nightly holds its lock; waiting 2 min"; sleep 120
done

cd "$ROOT/lab" || exit 1
"$PY" - <<'PYEOF' >>"$LOG" 2>&1
import datetime as dt, sys
from coachlab import config as C, guard as G
cfg = C.load()
now = dt.datetime.now(G.tz())
dl = now.replace(hour=23, minute=30, second=0, microsecond=0)
ok, why = G.wait_clear(cfg, dl, log=lambda m: print(dt.datetime.now(G.tz()).isoformat(timespec="seconds"), m, flush=True))
print("guard:", "clear" if ok else "BLOCKED", why, flush=True)
sys.exit(0 if ok else 4)
PYEOF
grc=$?
if [ "$grc" -ne 0 ]; then say "guard not clear (rc=$grc): stopped"; exit 4; fi

cd "$ROOT/asr" || exit 1
say "run"
"$PY" -m asrlab.nightly run --root "$ROOT" --deadline 23:30 >>"$LOG" 2>&1
rc=$?
case $rc in
  0) say "run finished" ;;
  3) say "another ASR run holds the lock"; exit 3 ;;
  4) say "run stopped (deadline or guard)" ;;
  *) say "run rc=$rc" ;;
esac
say "gate"
"$PY" -m asrlab.nightly gate --root "$ROOT" --deadline 23:45 >>"$LOG" 2>&1
grc=$?
say "gate rc=$grc"
if ls "$ROOT/asr/queue/"*.todo >/dev/null 2>&1; then
  say "experiments"; bash "$ROOT/asr/tools/experiments_pc.sh" >>"$LOG" 2>&1; say "experiments rc=$?"
fi
[ "$rc" -eq 0 ] && [ "$grc" -eq 0 ] && exit 0
[ "$rc" -eq 4 ] && exit 4
exit $((rc != 0 ? rc : grc))
