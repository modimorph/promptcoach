#!/bin/bash
set -e
D="$(cd "$(dirname "$0")" && pwd)"
scp "$D/pc-coach-dl.ps1" pc:C:/cluster/pc-coach-dl.ps1
ssh pc 'powershell -NoProfile -ExecutionPolicy Bypass -File C:\cluster\mk-task.ps1 cluster-pc-coach-dl C:\cluster\pc-coach-dl.ps1'
ssh pc 'schtasks /run /tn cluster-pc-coach-dl'
sleep 20
ssh pc 'powershell -NoProfile -Command "Get-Content C:\cluster\logs\pc-coach-dl.log -Tail 5"'
