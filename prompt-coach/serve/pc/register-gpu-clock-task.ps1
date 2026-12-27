$ps = "C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
$S = "C:\cluster\prompt-coach\serve"
$pri = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U -RunLevel Highest
$set = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 2) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$a = New-ScheduledTaskAction -Execute $ps -Argument "-NoProfile -ExecutionPolicy Bypass -File $S\gpu-clock-lock.ps1"
Register-ScheduledTask -TaskName "cluster-gpu-clock-lock" -Action $a -Trigger (New-ScheduledTaskTrigger -AtStartup) -Principal $pri -Settings $set -Force | Out-Null
$a = New-ScheduledTaskAction -Execute $ps -Argument "-NoProfile -ExecutionPolicy Bypass -File $S\gpu-clock-revert.ps1"
Register-ScheduledTask -TaskName "cluster-gpu-clock-revert" -Action $a -Principal $pri -Settings $set -Force | Out-Null
schtasks /query /fo list /tn cluster-gpu-clock-lock | Select-String "TaskName|Status"
schtasks /query /fo list /tn cluster-gpu-clock-revert | Select-String "TaskName|Status"
