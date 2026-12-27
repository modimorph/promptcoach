$ErrorActionPreference = "Stop"
$wsl = 'C:\Program Files\WSL\wsl.exe'
$pri = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U -RunLevel Limited
$set = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$a1 = New-ScheduledTaskAction -Execute $wsl -Argument '-d Ubuntu-24.04 -- python3 /mnt/c/cluster/voice-improve/ops/watchdog.py'
$t1 = New-ScheduledTaskTrigger -Daily -At 18:00
$t1.Repetition = (New-ScheduledTaskTrigger -Once -At 18:00 -RepetitionInterval (New-TimeSpan -Minutes 15) -RepetitionDuration (New-TimeSpan -Hours 5 -Minutes 50)).Repetition
$t1.StartBoundary = ((Get-Date).Date.AddDays(1).AddHours(18)).ToString('s')
Register-ScheduledTask -TaskName 'voice-improve-watchdog' -Action $a1 -Trigger $t1 -Principal $pri -Settings $set -Force | Out-Null
$a2 = New-ScheduledTaskAction -Execute $wsl -Argument '-d Ubuntu-24.04 -- python3 /mnt/c/cluster/voice-improve/ops/live_check.py'
$t2 = New-ScheduledTaskTrigger -Daily -At 08:30
$t2.StartBoundary = ((Get-Date).Date.AddDays(1).AddHours(8).AddMinutes(30)).ToString('s')
Register-ScheduledTask -TaskName 'voice-improve-morning' -Action $a2 -Trigger $t2 -Principal $pri -Settings $set -Force | Out-Null
'registered voice-improve-watchdog, voice-improve-morning'
