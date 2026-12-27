#!/bin/bash
set -e
cd "$(dirname "$0")/.."
swift build -q
python3 tools/mock_server.py --port 0 > /tmp/pc-mock.out &
MOCK=$!
trap 'kill $MOCK 2>/dev/null' EXIT
for _ in $(seq 50); do grep -q PORT /tmp/pc-mock.out && break; sleep 0.1; done
PORT=$(awk '/PORT/{print $2}' /tmp/pc-mock.out)
.build/debug/coachdemo --url "http://127.0.0.1:$PORT/v1" --log /tmp/promptcoach-demo-events.jsonl
