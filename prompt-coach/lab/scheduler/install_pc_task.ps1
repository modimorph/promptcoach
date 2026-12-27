$wsl = 'C:\Program Files\WSL\wsl.exe'
$act = New-ScheduledTaskAction -Execute $wsl -Argument '-d Ubuntu-24.04 -- bash /mnt/c/cluster/prompt-coach/lab/scheduler/pc_nightly.sh'
$trg = New-ScheduledTaskTrigger -Daily -At 19:00
$rep = New-ScheduledTaskTrigger -Once -At 19:00 -RepetitionInterval (New-TimeSpan -Minutes 30) -RepetitionDuration (New-TimeSpan -Hours 2)
$trg.Repetition = $rep.Repetition
$set = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Hours 4) -MultipleInstances IgnoreNew -StartWhenAvailable -WakeToRun
$pri = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U -RunLevel Limited
Register-ScheduledTask -TaskName 'cluster-coach-nightly' -Action $act -Trigger $trg -Settings $set -Principal $pri -Force
