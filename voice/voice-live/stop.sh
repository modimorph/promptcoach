#!/bin/bash
P="$HOME/cluster/voice-live/logs/live.pid"
if [ -f "$P" ] && kill "$(cat "$P")" 2>/dev/null; then echo "stopped $(cat "$P")"; rm -f "$P"
else pkill -f "voice-live/live/live.py" && echo "stopped" || echo "not running"; fi
