$ErrorActionPreference = "Continue"
$S = "C:\cluster\prompt-coach\serve"
$ps = "C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe"
$wsl = 'C:\Program Files\WSL\wsl.exe'
function Say($m) { "$(Get-Date -Format s) $m" }

Say "== power"
powercfg /change standby-timeout-ac 0; powercfg /change hibernate-timeout-ac 0; powercfg /change disk-timeout-ac 0
powercfg /change monitor-timeout-ac 15
powercfg /query SCHEME_CURRENT SUB_SLEEP | Select-String "GUID|Setting Index|Power Setting Index"
powercfg /query SCHEME_CURRENT SUB_DISK | Select-String "Power Setting Index"

Say "== shutdown tasks (report only, nothing deleted)"
Get-ScheduledTask | Where-Object { ($_.Actions | ForEach-Object { "$($_.Execute) $($_.Arguments)" }) -match "shutdown|poweroff|Stop-Computer" } |
  ForEach-Object { "$($_.TaskPath)$($_.TaskName) state=$($_.State)" }
schtasks /query /fo csv /v 2>$null | Select-String -Pattern "shutdown" | Select-Object -First 5

Say "== windows update active hours (08:00-00:00 = 16 h, the PC is off 00:00-08:00) and reboot risk"
$ux = "HKLM:\SOFTWARE\Microsoft\WindowsUpdate\UX\Settings"
Set-ItemProperty -Path $ux -Name ActiveHoursStart -Value 8 -ErrorAction SilentlyContinue
Set-ItemProperty -Path $ux -Name ActiveHoursEnd -Value 0 -ErrorAction SilentlyContinue
Get-ItemProperty $ux | Select-Object ActiveHoursStart, ActiveHoursEnd, IsActiveHoursEnabled | Format-List
Get-ItemProperty "HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU" -ErrorAction SilentlyContinue | Select-Object NoAutoRebootWithLoggedOnUsers, AUOptions | Format-List
Test-Path "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired"

Say "== nightly task 20:00-23:45"
$pri = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType S4U -RunLevel Limited
$act = New-ScheduledTaskAction -Execute $wsl -Argument '-d Ubuntu-24.04 -- bash /mnt/c/cluster/prompt-coach/lab/scheduler/pc_nightly.sh'
$trg = New-ScheduledTaskTrigger -Daily -At "20:00"
$rep = New-ScheduledTaskTrigger -Once -At "20:00" -RepetitionInterval (New-TimeSpan -Minutes 30) -RepetitionDuration (New-TimeSpan -Hours 3 -Minutes 30)
$trg.Repetition = $rep.Repetition
$set = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Hours 3 -Minutes 50) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName 'cluster-coach-nightly' -Action $act -Trigger $trg -Principal $pri -Settings $set -Force | Out-Null

Say "== blue-green tasks"
$setLong = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
$boot = @((New-ScheduledTaskTrigger -AtStartup))
foreach ($x in @(@("a", 8086), @("b", 8087))) {
  $a = New-ScheduledTaskAction -Execute $ps -Argument "-NoProfile -ExecutionPolicy Bypass -File $S\coach-serve.ps1 -ArmFile $S\arm-slot-$($x[0]).txt -Port $($x[1]) -Log C:\cluster\logs\coach-serve-$($x[1]).log"
  Register-ScheduledTask -TaskName "cluster-coach-slot-$($x[0])" -Action $a -Principal $pri -Settings $setLong -Force | Out-Null
}
$a = New-ScheduledTaskAction -Execute $ps -Argument "-NoProfile -ExecutionPolicy Bypass -File $S\coach-proxy-run.ps1"
Register-ScheduledTask -TaskName "cluster-coach-proxy" -Action $a -Trigger $boot -Principal $pri -Settings $setLong -Force | Out-Null
$a = New-ScheduledTaskAction -Execute $ps -Argument "-NoProfile -ExecutionPolicy Bypass -File $S\coach-watchdog.ps1"
$t = New-ScheduledTaskTrigger -Once -At (Get-Date).Date -RepetitionInterval (New-TimeSpan -Minutes 1)
$setW = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes 2) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -StartWhenAvailable
Register-ScheduledTask -TaskName "cluster-coach-watchdog" -Action $a -Trigger $t -Principal $pri -Settings $setW -Force | Out-Null

Say "== one-time cutover of :8085 (old: llama-server directly on :8085; new: proxy on :8085, llama on :8086)"
if (-not (Test-Path "$S\arms.json")) {
  [IO.File]::WriteAllText("$S\arms.json", '{"upstream": "http://127.0.0.1:8086", "explore_rate": 0.0, "champion": {"name": "base", "lora": null}, "challenger": null}', [Text.Encoding]::ASCII)
}
if (-not (Test-Path "$S\arm-slot-a.txt")) {
  $lines = @(Get-Content "$S\arm-default.txt" | Where-Object { $_ -notmatch '^(PORT|ALIAS)\s' })
  [IO.File]::WriteAllText("$S\arm-slot-a.txt", (($lines -join "`r`n") + "`r`nALIAS coach`r`n"), [Text.Encoding]::ASCII)
}
Set-Content -Encoding ascii "$S\live-slot.txt" "a"
schtasks /run /tn cluster-coach-slot-a | Out-Null
$ok = $false
for ($i = 0; $i -lt 60; $i++) { try { if ((Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:8086/health" -TimeoutSec 3).StatusCode -eq 200) { $ok = $true; break } } catch {}; Start-Sleep -Seconds 2 }
if (-not $ok) { Say "slot a did not become healthy: cutover NOT done, :8085 untouched"; exit 4 }
schtasks /change /tn cluster-coach-serve /disable | Out-Null
schtasks /end /tn cluster-coach-serve | Out-Null
& "$S\coach-stop.ps1" -Port 8085
schtasks /run /tn cluster-coach-proxy | Out-Null
for ($i = 0; $i -lt 20; $i++) { Start-Sleep -Milliseconds 500; if (Get-NetTCPConnection -LocalPort 8085 -State Listen -ErrorAction SilentlyContinue) { break } }
try { (Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:8085/health" -TimeoutSec 5).StatusCode } catch { Say "proxy :8085 not answering: $_" }
Say "== schtasks"
schtasks /query /fo list /tn cluster-coach-nightly | Select-String "TaskName|Next Run|Status"
foreach ($n in "cluster-coach-slot-a", "cluster-coach-slot-b", "cluster-coach-proxy", "cluster-coach-watchdog") { schtasks /query /fo list /tn $n | Select-String "TaskName|Status" }
