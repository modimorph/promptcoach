$stamp = Get-Date -Format 'yyyy-MM-dd-HHmm'
$log = "C:\cluster\voice-improve\logs\power-test-$stamp.log"
New-Item -ItemType Directory -Force (Split-Path $log) | Out-Null
function L($m) { Add-Content -Encoding ascii $log ((Get-Date).ToString('s') + ' ' + $m) }
L "power test start (user $env:USERNAME)"
try {
  Add-Type -AssemblyName System.Security
  $b = [IO.File]::ReadAllBytes('C:\cluster\voice-improve\state\dpapi_test.bin')
  $p = [Security.Cryptography.ProtectedData]::Unprotect($b, $null, 'CurrentUser')
  $t = [Text.Encoding]::UTF8.GetString($p)
  if ($t -eq 'voice-improve dpapi test') { L 'DPAPI S4U unprotect: PASS' } else { L 'DPAPI S4U unprotect: FAIL (wrong text)' }
} catch { L ('DPAPI S4U unprotect: FAIL ' + $_.Exception.GetType().Name + ': ' + $_.Exception.Message) }
$pv = (whoami /priv | Select-String 'SeShutdownPrivilege' | Out-String).Trim()
if ($pv) { L ('S4U token has: ' + ($pv -replace '\s+', ' ')) } else { L 'S4U token has NO SeShutdownPrivilege' }
& 'C:\Program Files\WSL\wsl.exe' -d Ubuntu-24.04 -- bash /mnt/c/cluster/voice-improve/power/pc_test.sh "/mnt/c/cluster/voice-improve/logs/power-test-$stamp.log"
L "power test end rc=$LASTEXITCODE"
