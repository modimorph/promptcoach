#!/bin/bash
cd "$HOME/cluster/voice-live"
case " $* " in *" --stream "*) export VOICE_LIVE_ENGINE=stream; echo "engine: streaming v1";; *) export VOICE_LIVE_ENGINE=phrase;; esac
for ((i=1; i<=$#; i++)); do if [ "${!i}" = "--preset" ]; then j=$((i+1)); export VOICE_LIVE_PRESET="${!j}" VOICE_LIVE_ENGINE=stream; echo "preset: ${!j}"; fi; done
PORT=${PRACTICE_PORT:-8794}
if ! curl -s -o /dev/null "http://127.0.0.1:$PORT/" 2>/dev/null; then :; fi
TOK=$(cat "$HOME/.config/voice-live/token" 2>/dev/null)
( sleep 2; open "http://127.0.0.1:$PORT/?k=$TOK" ) &
exec .venv/bin/python live/practice.py
