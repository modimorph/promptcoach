ps aux | grep -E "snapshot_download|git clone|python -" | grep -v grep | wc -l; du -sm ~/newtts/* 2>/dev/null; cat /mnt/c/cluster/newtts_dl_*.log | tr '\r' '\n' | tail -4 | cut -c1-150
