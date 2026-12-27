param([Parameter(Mandatory=$true)][ValidateSet("rw","tts","asr")][string]$Step, [switch]$Force)
$flag = "C:\cluster\voice-improve\state\live.flag"
if ((Test-Path $flag) -and -not $Force) {
  $age = ((Get-Date) - (Get-Item $flag).LastWriteTime).TotalSeconds
  if ($age -lt 600) { "REFUSED: live use $([int]$age) s ago (need 600 s idle)"; exit 2 }
}
$live = "C:\cluster\voice-live"; $stg = "$live\staged-v4"
function Put($f) { if (-not (Test-Path "$live\$f.bak-20261122-capture")) { Copy-Item "$live\$f" "$live\$f.bak-20261122-capture" }; Copy-Item "$stg\$f" "$live\$f" -Force }
$wsl = "C:\Program Files\WSL\wsl.exe"
switch ($Step) {
  "rw" {
    Put "rw_proxy.py"
    schtasks /end /tn voice-live-rwproxy | Out-Null
    Get-CimInstance Win32_Process -Filter "Name='python.exe'" | ? { $_.CommandLine -match 'rw_proxy.py' } | % { Stop-Process -Id $_.ProcessId -Force }
    Start-Sleep 1; schtasks /run /tn voice-live-rwproxy | Out-Null; Start-Sleep 3
    $h = (curl.exe -s -m 5 http://127.0.0.1:8097/health); "rw health: $h"
  }
  "tts" {
    Put "vl_tts_server.py"
    schtasks /end /tn voice-live-tts | Out-Null
    & $wsl -d Ubuntu-24.04 -- bash -c "pkill -f run_tts.sh; pkill -f vl_tts_server.py; true"
    Start-Sleep 1; schtasks /run /tn voice-live-tts | Out-Null
    for ($i=0; $i -lt 30; $i++) { Start-Sleep 2; $h = (curl.exe -s -m 3 http://127.0.0.1:8098/health); if ($h) { break } }
    "tts health: $h"
  }
  "asr" {
    Put "asr_server.py"
    schtasks /end /tn voice-live-asr | Out-Null
    & $wsl -d Ubuntu-24.04 -- bash -c "pkill -f run_asr.sh; pkill -f asr_server.py; true"
    Start-Sleep 1; schtasks /run /tn voice-live-asr | Out-Null
    for ($i=0; $i -lt 60; $i++) { Start-Sleep 3; $h = (curl.exe -s -m 3 http://127.0.0.1:8790/health); if ($h) { break } }
    "asr health: $h"
  }
}
"collector: " + (curl.exe -s -m 3 http://127.0.0.1:18791/health)
