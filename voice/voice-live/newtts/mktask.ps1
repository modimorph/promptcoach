$a=New-ScheduledTaskAction -Execute "C:\Program Files\WSL\wsl.exe" -Argument '-d Ubuntu-24.04 -- bash /mnt/c/cluster/oldproj_dl_all.sh'
$p=New-ScheduledTaskPrincipal -UserId "ghozt\owners" -LogonType S4U -RunLevel Limited
$s=New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 6)
Register-ScheduledTask -TaskName cluster-newtts-dl -Action $a -Principal $p -Settings $s -Force | out-null
schtasks /run /tn cluster-newtts-dl
