$ErrorActionPreference = "Stop"
$wsl = 'C:\Program Files\WSL\wsl.exe'
$pri = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U -RunLevel Limited
$act = New-ScheduledTaskAction -Execute $wsl -Argument '-d Ubuntu-24.04 -- bash /mnt/c/cluster/prompt-coach/serve/pc/day_lab.sh'
$trg = New-ScheduledTaskTrigger -Daily -At 14:00
$set = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Hours 5) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'cluster-coach-daylab' -Action $act -Trigger $trg -Principal $pri -Settings $set -Force | Out-Null
'registered cluster-coach-daylab'
