#!/bin/bash
set -u
S="$1"; shift
N="asr-$(date +%s)-$$.sh"
ssh -o ConnectTimeout=15 pc "powershell -NoProfile -Command New-Item -ItemType Directory -Force -Path C:\cluster\tmp | Out-Null" >/dev/null 2>&1
scp -q "$S" "pc:C:/cluster/tmp/$N" || exit 90
ssh pc "& 'C:\Program Files\WSL\wsl.exe' -d Ubuntu-24.04 -- bash /mnt/c/cluster/tmp/$N $*"
rc=$?
ssh pc "Remove-Item C:\cluster\tmp\\$N" >/dev/null 2>&1
exit $rc
