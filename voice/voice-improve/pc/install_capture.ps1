$uid_ = (Get-ScheduledTask -TaskName voice-improve-nightly).Principal.UserId
$p = New-ScheduledTaskPrincipal -UserId $uid_ -LogonType S4U -RunLevel Limited
$wsl = "C:\Program Files\WSL\wsl.exe"
$sCap = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) `
        -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew -StartWhenAvailable
$sPur = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1) -StartWhenAvailable
Register-ScheduledTask -TaskName "voice-improve-capture" -Principal $p -Settings $sCap -Trigger (New-ScheduledTaskTrigger -AtStartup) `
  -Action (New-ScheduledTaskAction -Execute $wsl -Argument "-d Ubuntu-24.04 -- bash /mnt/c/cluster/voice-improve/capture/run_collector.sh") -Force | Out-Null
Register-ScheduledTask -TaskName "voice-improve-purge" -Principal $p -Settings $sPur -Trigger (New-ScheduledTaskTrigger -Daily -At "09:30") `
  -Action (New-ScheduledTaskAction -Execute $wsl -Argument "-d Ubuntu-24.04 -- bash /mnt/c/cluster/voice-improve/capture/run_purge.sh") -Force | Out-Null
foreach ($n in "voice-improve-capture","voice-improve-purge") { "$n " + (Get-ScheduledTask -TaskName $n).State }
