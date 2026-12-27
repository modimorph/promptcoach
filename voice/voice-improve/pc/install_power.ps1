$ErrorActionPreference = "Stop"
$root = 'C:\cluster\voice-improve'
New-Item -ItemType Directory -Force "$root\state", "$root\logs" | Out-Null
Add-Type -AssemblyName System.Security
try {
  $blob = [Security.Cryptography.ProtectedData]::Protect([Text.Encoding]::UTF8.GetBytes('voice-improve dpapi test'), $null, 'CurrentUser')
  [IO.File]::WriteAllBytes("$root\state\dpapi_test.bin", $blob)
  'DPAPI protect in this session: OK'
} catch { 'DPAPI protect in this session: FAIL ' + $_.Exception.GetType().Name }
$set = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 20) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$pri = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U -RunLevel Limited
$act = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -ExecutionPolicy Bypass -File $root\power\pc_test.ps1"
Register-ScheduledTask -TaskName 'voice-improve-power-test' -Action $act -Principal $pri -Settings $set -Force | Out-Null
'registered voice-improve-power-test (S4U, on demand)'
$set2 = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$pri2 = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
$act2 = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument "//B $root\power\idle.vbs"
$trg2 = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
Register-ScheduledTask -TaskName 'voice-improve-idle' -Action $act2 -Trigger $trg2 -Principal $pri2 -Settings $set2 -Force | Out-Null
'registered voice-improve-idle (Interactive, at logon)'
