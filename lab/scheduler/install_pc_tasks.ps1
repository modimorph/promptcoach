$ErrorActionPreference = "Stop"
$ps  = "C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
$wsl = 'C:\Program Files\WSL\wsl.exe'
$pri = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U -RunLevel Limited

$act = New-ScheduledTaskAction -Execute $ps -Argument "-NoProfile -ExecutionPolicy Bypass -File C:\cluster\prompt-coach\serve\coach-serve.ps1 -ArmFile C:\cluster\prompt-coach\serve\arm-default.txt"
$trg = @((New-ScheduledTaskTrigger -AtStartup), (New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME))
$set = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName 'cluster-coach-serve' -Action $act -Trigger $trg -Principal $pri -Settings $set -Force | Out-Null

$act = New-ScheduledTaskAction -Execute $wsl -Argument '-d Ubuntu-24.04 -- bash /mnt/c/cluster/prompt-coach/lab/scheduler/pc_nightly.sh'
$trg = New-ScheduledTaskTrigger -Daily -At "2026-11-21 19:00"
$rep = New-ScheduledTaskTrigger -Once -At "2026-11-21 19:00" -RepetitionInterval (New-TimeSpan -Minutes 30) -RepetitionDuration (New-TimeSpan -Hours 2)
$trg.Repetition = $rep.Repetition
$set = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Hours 2 -Minutes 35) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'cluster-coach-nightly' -Action $act -Trigger $trg -Principal $pri -Settings $set -Force | Out-Null

$act = New-ScheduledTaskAction -Execute $wsl -Argument '-d Ubuntu-24.04 -- bash /mnt/c/cluster/prompt-coach/lab/scheduler/pc_sync.sh'
$trg = New-ScheduledTaskTrigger -Daily -At 18:15
$set = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 15) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'cluster-coach-sync' -Action $act -Trigger $trg -Principal $pri -Settings $set -Force | Out-Null
'registered'
