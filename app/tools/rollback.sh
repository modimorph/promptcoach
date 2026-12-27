#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
SRC="${1:-$(cat backup-apps/LATEST 2>/dev/null || true)}"
[ -n "$SRC" ] && [ -d "$SRC" ] || { echo "no backup found (backup-apps/LATEST)"; exit 2; }
DEST=/Applications/PromptCoach.app
codesign --verify --strict "$SRC"
rm -rf "$DEST.new"; ditto "$SRC" "$DEST.new"; rm -rf "$DEST"; mv "$DEST.new" "$DEST"
echo "Restored: $SRC -> $DEST ($(defaults read "$DEST/Contents/Info" CFBundleShortVersionString))"
if launchctl print "gui/$(id -u)/com.cluster.coach.app" >/dev/null 2>&1; then
    launchctl kickstart -k "gui/$(id -u)/com.cluster.coach.app" && echo "Restarted by launchd"
else
    pkill -x PromptCoach 2>/dev/null || true; sleep 1; open "$DEST"
fi
