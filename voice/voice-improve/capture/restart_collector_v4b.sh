#!/bin/bash
pid=$(pgrep -f '^python /mnt/c/cluster/voice-improve/capture/collector\.py$')
n=$(echo $pid | wc -w)
echo "collector pid(s): ${pid:-none}"
[ "$n" -eq 1 ] || { echo "ABORT: expected exactly 1 match, got $n"; exit 1; }
[ "${1:-}" = dry ] && { ps -o pid,args -p "$pid"; curl -s http://127.0.0.1:18791/health; echo; exit 0; }
kill "$pid"; sleep 10
curl -s http://127.0.0.1:18791/health; echo
