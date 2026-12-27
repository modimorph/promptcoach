#!/usr/bin/env bash
set -euo pipefail

SRC="${VI_ROOT:-/mnt/c/cluster/voice-improve}"
DST="${VI_Y10_DIR:-/opt/vi-eval-ro}"
DRY=0
[ "${1:-}" = "--dry-run" ] && DRY=1

run() { if [ "$DRY" = 1 ]; then echo "DRY: $*"; else "$@"; fi; }

if [ "$DRY" = 0 ] && [ "$(id -u)" != "0" ]; then
  echo "lock_eval.sh: needs root (Y10: one sudo, run by the user or with the user's approval). Nothing changed." >&2
  exit 3
fi
[ -d "$SRC/eval" ] || { echo "lock_eval.sh: no $SRC/eval" >&2; exit 2; }
[ -f "$SRC/state/lock/EXPECTED.sha256" ] || { echo "lock_eval.sh: no expected hashes (the lead writes them first)" >&2; exit 2; }

if ! VI_Y10_DIR=/nonexistent python3 "$SRC/queue/verify_eval.py" --root "$SRC" \
     --expected "$SRC/state/lock/EXPECTED.sha256" --phase start --status-dir "$(mktemp -d)" ; then
  echo "lock_eval.sh: source does not match the expected hashes: not frozen" >&2
  exit 1
fi

STAMP="$(date +%Y%m%d-%H%M%S)"
if [ -e "$DST" ]; then
  run chmod -R u+w "$DST"
  run mv "$DST" "$DST.old-$STAMP"
fi
run mkdir -p "$DST/queue"
run cp -a "$SRC/eval" "$DST/eval"
[ "$DRY" = 1 ] || find "$DST/eval" -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
for f in queue/promote.py queue/verify_eval.py queue/arms.toml; do
  if [ -f "$SRC/$f" ]; then run cp -a "$SRC/$f" "$DST/$f"; else echo "note: $f absent (hashed as MISSING)"; fi
done
run cp -a "$SRC/state/lock/EXPECTED.sha256" "$DST/EXPECTED.sha256"

run chown -R root:root "$DST"
run find "$DST" -type d -exec chmod 0555 {} +
run find "$DST" -type f -exec chmod 0444 {} +

if [ "$DRY" = 0 ]; then
  PYTHONDONTWRITEBYTECODE=1 VI_Y10_DIR="$DST" python3 "$DST/queue/verify_eval.py" --root "$DST" \
    --phase start --status-dir "$(mktemp -d)"
fi
echo "lock_eval.sh: done (dst=$DST, dry=$DRY, $STAMP)"
