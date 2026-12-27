$ErrorActionPreference = "Stop"
$wsl = 'C:\Program Files\WSL\wsl.exe'
$pri = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U -RunLevel Limited
$act = New-ScheduledTaskAction -Execute $wsl -Argument '-d Ubuntu-24.04 -- bash /mnt/c/cluster/voice-improve/nightly.sh'
$trg = New-ScheduledTaskTrigger -Daily -At 18:00
$set = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Hours 6) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'voice-improve-nightly' -Action $act -Trigger $trg -Principal $pri -Settings $set -Force | Out-Null
'registered voice-improve-nightly'
