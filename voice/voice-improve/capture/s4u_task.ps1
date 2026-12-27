$uid_ = (Get-ScheduledTask -TaskName voice-improve-nightly).Principal.UserId
$p = New-ScheduledTaskPrincipal -UserId $uid_ -LogonType S4U -RunLevel Limited
Register-ScheduledTask -TaskName "voice-improve-s4utest" -Principal $p -Action (New-ScheduledTaskAction -Execute "C:\Program Files\WSL\wsl.exe" -Argument "-d Ubuntu-24.04 -- bash /mnt/c/cluster/voice-improve/capture/s4u_read.sh") -Force | Out-Null
schtasks /run /tn voice-improve-s4utest | Out-Null
Start-Sleep 20
Get-Content C:\cluster\voice-improve\logs\s4u_test.log -Tail 3
Unregister-ScheduledTask -TaskName voice-improve-s4utest -Confirm:$false
"task removed"
