#!/bin/bash
cd "$(dirname "$0")/.."
BIN="${1:-.build/release/PromptCoach}"
[ -f "$BIN" ] || { echo "release_guard: no binary at $BIN"; exit 2; }
HITS=$(strings -a "$BIN" | grep -F -f tools/release_fixtures.txt | sort -u)
if [ -n "$HITS" ]; then echo "release_guard: FAIL, fixture text in $BIN:"; echo "$HITS" | sed 's/^/  /'; exit 1; fi
echo "release_guard: PASS ($BIN has no fixture text)"
