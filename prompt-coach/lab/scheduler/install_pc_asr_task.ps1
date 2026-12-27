$ErrorActionPreference = "Stop"
$wsl = 'C:\Program Files\WSL\wsl.exe'
$pri = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U -RunLevel Limited
$act = New-ScheduledTaskAction -Execute $wsl -Argument '-d Ubuntu-24.04 -- bash /mnt/c/cluster/prompt-coach/lab/scheduler/pc_asr_nightly.sh'
$trg = New-ScheduledTaskTrigger -Daily -At 21:30
$set = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Hours 2 -Minutes 20) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'cluster-coach-asr' -Action $act -Trigger $trg -Principal $pri -Settings $set -Force | Out-Null
'registered'
