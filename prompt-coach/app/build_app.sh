#!/bin/bash
set -e
cd "$(dirname "$0")"
OPEN=0; INSTALL=1
for a in "$@"; do case "$a" in --open) OPEN=1;; --no-install) INSTALL=0;; *) echo "unknown flag $a"; exit 2;; esac; done
BUNDLE_ID=local.promptcoach.app
swift build -c release
tools/release_guard.sh .build/release/PromptCoach
APP="$PWD/dist/PromptCoach.app"
rm -rf "$APP"; mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
cp Resources/AppIcon.icns "$APP/Contents/Resources/AppIcon.icns"
cp .build/release/PromptCoach "$APP/Contents/MacOS/PromptCoach"
cat > "$APP/Contents/Info.plist" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>$BUNDLE_ID</string>
<key>CFBundleName</key><string>PromptCoach</string>
<key>CFBundleDisplayName</key><string>Prompt Coach</string>
<key>CFBundleExecutable</key><string>PromptCoach</string>
<key>CFBundleIconFile</key><string>AppIcon</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleVersion</key><string>0.2</string>
<key>CFBundleShortVersionString</key><string>0.2</string>
<key>LSUIElement</key><true/>
<key>LSMinimumSystemVersion</key><string>13.0</string>
</dict></plist>
PL
ID=$(tools/make_signing_identity.sh)
echo "Signing identity: $ID"
codesign --force --sign "$ID" --identifier "$BUNDLE_ID" "$APP"
codesign --verify --strict "$APP"
codesign -d -r- "$APP" 2>&1 | grep designated
echo "Built: $APP"
[ "$INSTALL" = 1 ] || exit 0
if [ -w /Applications ]; then DEST=/Applications; else DEST="$HOME/Applications"; mkdir -p "$DEST"; fi
rm -rf "$DEST/PromptCoach.app.new"
ditto "$APP" "$DEST/PromptCoach.app.new"
rm -rf "$DEST/PromptCoach.app"
mv "$DEST/PromptCoach.app.new" "$DEST/PromptCoach.app"
echo "Installed: $DEST/PromptCoach.app"
if launchctl print "gui/$(id -u)/com.cluster.coach.app" >/dev/null 2>&1; then
    launchctl kickstart -k "gui/$(id -u)/com.cluster.coach.app" && echo "Restarted by launchd (kickstart -k)"
else
    pkill -x PromptCoach 2>/dev/null && sleep 1 && open "$DEST/PromptCoach.app" || true
fi
want=$(stat -f %i "$DEST/PromptCoach.app/Contents/MacOS/PromptCoach")
for _ in $(seq 30); do
    pid=$(pgrep -x PromptCoach | head -1)
    [ -n "$pid" ] && got=$(lsof -a -p "$pid" -d txt -Fi 2>/dev/null | sed -n 's/^i//p' | head -1) && [ "$got" = "$want" ] && break
    sleep 0.5
done
if [ -n "${pid:-}" ] && [ "${got:-}" = "$want" ]; then echo "Running: pid $pid = installed binary (inode $want)"
else echo "WARNING: the running PromptCoach is not the installed binary (want inode $want, got ${got:-none})"; fi
if [ -f "$HOME/.config/prompt-coach/editor/installed" ]; then install -m 755 tools/pc-editor "$HOME/.config/prompt-coach/bin/pc-editor"; echo "Helper: updated"; fi
[ "$OPEN" = 1 ] && open "$DEST/PromptCoach.app" && echo "Started. Follow the window."
exit 0
