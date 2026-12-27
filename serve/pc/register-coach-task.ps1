$ps = "C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
$arg = "-NoProfile -ExecutionPolicy Bypass -File C:\cluster\prompt-coach\serve\coach-serve.ps1 -ArmFile C:\cluster\prompt-coach\serve\arm-default.txt"
$act = New-ScheduledTaskAction -Execute $ps -Argument $arg
$trg = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$pri = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U -RunLevel Limited
$set = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName "cluster-coach-serve" -Action $act -Trigger $trg -Principal $pri -Settings $set -Force | Out-Null
schtasks /query /tn cluster-coach-serve
