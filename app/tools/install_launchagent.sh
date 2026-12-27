#!/bin/bash
set -e
APP="$(cd "$(dirname "$0")/.." && pwd)/dist/PromptCoach.app/Contents/MacOS/PromptCoach"
for c in /Applications/PromptCoach.app "$HOME/Applications/PromptCoach.app"; do [ -x "$c/Contents/MacOS/PromptCoach" ] && APP="$c/Contents/MacOS/PromptCoach" && break; done
LABEL=local.promptcoach.app
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOM="gui/$(id -u)"
case "${1:-install}" in
  install)
    [ -x "$APP" ] || { echo "Build first: $(dirname "$0")/../build_app.sh"; exit 1; }
    mkdir -p "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
    cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key><array><string>$APP</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
  <key>ThrottleInterval</key><integer>10</integer>
  <key>ProcessType</key><string>Interactive</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/PromptCoach.log</string>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/PromptCoach.log</string>
</dict></plist>
PL
    plutil -lint "$PLIST"
    launchctl bootout "$DOM/$LABEL" 2>/dev/null || true
    launchctl bootstrap "$DOM" "$PLIST"
    echo "Installed and started. Log: ~/Library/Logs/PromptCoach.log"
    ;;
  uninstall)
    launchctl bootout "$DOM/$LABEL" 2>/dev/null || true
    rm -f "$PLIST"; echo "Removed."
    ;;
  status) launchctl print "$DOM/$LABEL" 2>&1 | grep -E "state|pid|last exit" || echo "not loaded" ;;
esac
