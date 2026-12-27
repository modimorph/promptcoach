#!/bin/bash
OUT=$1; : > "$OUT"
while pgrep -f "selftest.py" >/dev/null; do
  ps -axo pid=,pcpu=,rss=,comm= | grep -E "applestt|Python|python|mlx_audio" | awk -v t=$(date +%s.%N 2>/dev/null || date +%s) '{print t, $0}' >> "$OUT"
  sleep 0.5
done
