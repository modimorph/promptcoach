#!/bin/bash
set -e
cd "$(dirname "$0")"
APP="$PWD/dist/PromptCoach.app"
[ -d "$APP" ] || ./build_app.sh --no-install
DMG="$PWD/dist/PromptCoach.dmg"
S=$(mktemp -d /tmp/pc-dmg.XXXXXX); trap 'rm -rf "$S"' EXIT
ditto "$APP" "$S/PromptCoach.app"
ln -s /Applications "$S/Applications"
rm -f "$DMG"
hdiutil create -quiet -volname "Prompt Coach" -srcfolder "$S" -fs HFS+ -format UDZO -ov "$DMG"
hdiutil verify -quiet "$DMG"
echo "Made: $DMG ($(du -h "$DMG" | cut -f1))"
