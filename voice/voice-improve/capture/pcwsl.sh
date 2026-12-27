#!/bin/bash
f="$1"; shift
b=$(basename "$f")
scp -q "$f" "pc:C:/cluster/voice-improve/capture_run_$b" || exit 1
ssh pc "& 'C:\\Program Files\\WSL\\wsl.exe' -d Ubuntu-24.04 -- bash /mnt/c/cluster/voice-improve/capture_run_$b $*" 2>&1 | tr -d '\r'
