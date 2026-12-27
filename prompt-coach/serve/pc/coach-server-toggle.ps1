param([ValidateSet("stop","start")][string]$Action = "stop")
$S = "C:\cluster\prompt-coach\serve"
if ($Action -eq "stop") {
  Set-Content -Encoding ascii "$S\server-off.flag" (Get-Date -Format s)
  foreach ($s in "a","b") { schtasks /end /tn "cluster-coach-slot-$s" | Out-Null }
  foreach ($p in 8086,8087) { & "$S\coach-stop.ps1" -Port $p }
  "server stopped; flag set (the watchdog will not restart it). Back on: coach start-server"
} else {
  Remove-Item "$S\server-off.flag" -ErrorAction SilentlyContinue
  schtasks /run /tn cluster-coach-watchdog | Out-Null
  "flag removed; the watchdog starts the slot within 1-2 minutes"
}
