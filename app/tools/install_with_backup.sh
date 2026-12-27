#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
APP="$PWD/dist/PromptCoach.app"
DEST=/Applications/PromptCoach.app
BK="$PWD/backup-apps"
codesign --verify --strict "$APP"
mkdir -p "$BK"
if [ -d "$DEST" ]; then
    STAMP=$(date +%Y%m%d-%H%M%S)
    ditto "$DEST" "$BK/PromptCoach-$STAMP.app"
    OLDV=$(defaults read "$DEST/Contents/Info" CFBundleShortVersionString 2>/dev/null || echo "?")
    NEWV=$(defaults read "$APP/Contents/Info" CFBundleShortVersionString 2>/dev/null || echo "?")
    if [ "$OLDV" != "$NEWV" ] || [ ! -s "$BK/LATEST" ]; then echo "$BK/PromptCoach-$STAMP.app" > "$BK/LATEST"; fi
    echo "Backup: $BK/PromptCoach-$STAMP.app"
fi
rm -rf "$DEST.new"
ditto "$APP" "$DEST.new"
rm -rf "$DEST"
mv "$DEST.new" "$DEST"
echo "Installed: $DEST ($(defaults read "$DEST/Contents/Info" CFBundleShortVersionString))"
if launchctl print "gui/$(id -u)/com.cluster.coach.app" >/dev/null 2>&1; then
    launchctl kickstart -k "gui/$(id -u)/com.cluster.coach.app" && echo "Restarted by launchd"
else
    pkill -x PromptCoach 2>/dev/null || true; sleep 1; open "$DEST"
fi
want=$(stat -f %i "$DEST/Contents/MacOS/PromptCoach"); got=""; pid=""
for _ in $(seq 30); do
    pid=$(pgrep -x PromptCoach | head -1 || true)
    [ -n "$pid" ] && got=$(lsof -a -p "$pid" -d txt -Fi 2>/dev/null | sed -n 's/^i//p' | head -1) && [ "$got" = "$want" ] && break
    sleep 0.5
done
if [ -n "$pid" ] && [ "$got" = "$want" ]; then echo "Running: pid $pid = installed binary"; else echo "WARNING: running app is not the installed binary"; exit 1; fi
