$S = "C:\cluster\prompt-coach\serve"
$log = "C:\cluster\logs\coach-watchdog.log"
function Log($m) { "$(Get-Date -Format s) $m" | Out-File -Append -Encoding ascii $log }
if (-not (Get-NetTCPConnection -LocalPort 8085 -State Listen -ErrorAction SilentlyContinue)) { Log "proxy down: start"; schtasks /run /tn cluster-coach-proxy | Out-Null }
if (Test-Path "$S\server-off.flag") { exit 0 }
$lock = "$S\swap.lock"
if ((Test-Path $lock) -and ((Get-Date) - (Get-Item $lock).LastWriteTime).TotalMinutes -lt 10) { exit 0 }
$slot = if (Test-Path "$S\live-slot.txt") { (Get-Content "$S\live-slot.txt" | Select-Object -First 1).Trim() } else { "a" }
$port = if ($slot -eq "b") { 8087 } else { 8086 }
if (-not (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)) { Log "slot $slot :$port down: start"; schtasks /run /tn "cluster-coach-slot-$slot" | Out-Null }

$sslot = if ($slot -eq "b") { "a" } else { "b" }
$sport = if ($sslot -eq "b") { 8087 } else { 8086 }
$off = "$S\standby-off.flag"
$hm = (Get-Date).Hour * 60 + (Get-Date).Minute
$sUp = [bool](Get-NetTCPConnection -LocalPort $sport -State Listen -ErrorAction SilentlyContinue)
if ($hm -ge 1135 -and $hm -lt 1430) {
  if (-not (Test-Path $off)) { Set-Content -Encoding ascii $off (Get-Date -Format s); Log "training window: standby off" }
  if ($sUp) { Log "training window: stop standby $sslot :$sport"; schtasks /end /tn "cluster-coach-slot-$sslot" | Out-Null; & "$S\coach-stop.ps1" -Port $sport | Out-Null }
} else {
  if (Test-Path $off) { Remove-Item $off -ErrorAction SilentlyContinue; Log "window over: standby on" }
  if (-not $sUp) {
    $la = "$S\arm-slot-$slot.txt"; $sa = "$S\arm-slot-$sslot.txt"
    if ((Test-Path $la) -and ((Get-Content -Raw $la) -ne $(if (Test-Path $sa) { Get-Content -Raw $sa } else { "" }))) {
      if (Test-Path $sa) { Copy-Item $sa "$sa.prev" -Force }
      Copy-Item $la $sa -Force; Log "standby $sslot arm synced from live $slot"
    }
    Log "standby $sslot :$sport down: start"; schtasks /run /tn "cluster-coach-slot-$sslot" | Out-Null
  }
}
