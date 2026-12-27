#!/bin/bash
set -e
cd "$HOME/cluster/voice-live"
case " $* " in *" --listen "*) LISTEN=1;; esac
if [ -z "$LISTEN" ] && ! system_profiler SPAudioDataType 2>/dev/null | grep -q "BlackHole 2ch"; then
  echo "BlackHole 2ch is not installed. Run: brew install --cask blackhole-2ch  (asks for your Mac password)"; exit 1
fi
echo $$ > logs/live.pid
exec .venv/bin/python live/live.py --mode MUTE "$@"
