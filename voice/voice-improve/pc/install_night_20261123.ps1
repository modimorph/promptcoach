$ErrorActionPreference = "Stop"
$wsl = 'C:\Program Files\WSL\wsl.exe'
$pri = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U -RunLevel Limited
$act = New-ScheduledTaskAction -Execute $wsl -Argument '-d Ubuntu-24.04 -- bash /mnt/c/cluster/voice-improve/queue/night_run.sh'
$trg = New-ScheduledTaskTrigger -AtStartup
$trg.Delay = 'PT3M'
$set = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Hours 15) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'voice-train-night-20261123' -Action $act -Trigger $trg -Principal $pri -Settings $set -Force | Out-Null
'registered voice-train-night-20261123'
