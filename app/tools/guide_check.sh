#!/bin/bash
set -e
cd "$(dirname "$0")/.."
KIND="${1:-inputMonitoring}"; OUT="${2:-docs/guide-live-$KIND.png}"
P=~/.config/prompt-coach/guide-probe.json
rm -f "$P"
open -n -a /Applications/PromptCoach.app --args --guide-demo "$KIND" 30
for _ in $(seq 40); do sleep 0.5; [ -f "$P" ] && grep -q '"card"' "$P" && break; done
sleep 2; cp "$P" /tmp/pc-guide-probe.json
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print("ax:", d["ax"], "| target:", d.get("target","none (nothing marked)"))' /tmp/pc-guide-probe.json
T=$(python3 -c 'import os;print(os.path.realpath(__import__("tempfile").gettempdir()))')
for id in $(python3 -c 'import json; d=json.load(open("/tmp/pc-guide-probe.json")); print(" ".join(str(d[k]["id"]) for k in ("settings","pointer","card") if k in d))'); do
  screencapture -x -o -l"$id" "${TMPDIR:-/tmp/}pc-win-$id.png" || echo "capture failed for window $id"
done
[ -x .build/debug/PromptCoach ] || swift build -q
.build/debug/PromptCoach --compose-shot /tmp/pc-guide-probe.json "$OUT"
