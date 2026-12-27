$p = New-ScheduledTaskPrincipal -UserId (Get-ScheduledTask -TaskName cluster-coach-proxy).Principal.UserId -LogonType S4U -RunLevel Limited
$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) `
     -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew -StartWhenAvailable
$t = New-ScheduledTaskTrigger -AtStartup
$tasks = @{
  "voice-live-tts" = New-ScheduledTaskAction -Execute "C:\Program Files\WSL\wsl.exe" -Argument "-d Ubuntu-24.04 -- bash /mnt/c/cluster/voice-live/run_tts.sh";
  "voice-live-rw" = New-ScheduledTaskAction -Execute "C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe" -Argument "-NoProfile -ExecutionPolicy Bypass -File C:\cluster\voice-live\run_rw.ps1" -WorkingDirectory "C:\cluster\voice-live";
  "voice-live-rwproxy" = New-ScheduledTaskAction -Execute "C:\cluster\voice-live\venv\Scripts\python.exe" -Argument "C:\cluster\voice-live\rw_proxy.py 0.0.0.0:8097 127.0.0.1:18097" -WorkingDirectory "C:\cluster\voice-live";
  "voice-live-fwd" = New-ScheduledTaskAction -Execute "C:\cluster\voice-live\venv\Scripts\python.exe" -Argument "C:\cluster\voice-live\tcp_fwd.py 0.0.0.0:8098 127.0.0.1:18098" -WorkingDirectory "C:\cluster\voice-live"
}
foreach ($n in $tasks.Keys) {
  Register-ScheduledTask -TaskName $n -Action $tasks[$n] -Principal $p -Settings $s -Trigger $t -Force | Out-Null
  schtasks /run /tn $n | Out-Null
  "$n " + (Get-ScheduledTask -TaskName $n).State
}
