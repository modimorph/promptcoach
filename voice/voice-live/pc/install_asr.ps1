$p = New-ScheduledTaskPrincipal -UserId (Get-ScheduledTask -TaskName cluster-coach-proxy).Principal.UserId -LogonType S4U -RunLevel Limited
$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew -StartWhenAvailable
$t = New-ScheduledTaskTrigger -AtStartup
$tasks = @{
  "voice-live-asr" = New-ScheduledTaskAction -Execute "C:\Program Files\WSL\wsl.exe" -Argument "-d Ubuntu-24.04 -- bash /mnt/c/cluster/voice-live/run_asr.sh";
  "voice-live-asrfwd" = New-ScheduledTaskAction -Execute "C:\cluster\voice-live\venv\Scripts\python.exe" -Argument "C:\cluster\voice-live\tcp_fwd.py 0.0.0.0:8790 127.0.0.1:18790" -WorkingDirectory "C:\cluster\voice-live"
}
foreach ($n in $tasks.Keys) {
  Register-ScheduledTask -TaskName $n -Action $tasks[$n] -Principal $p -Settings $s -Trigger $t -Force | Out-Null
  schtasks /run /tn $n | Out-Null
  "$n " + (Get-ScheduledTask -TaskName $n).State
}
