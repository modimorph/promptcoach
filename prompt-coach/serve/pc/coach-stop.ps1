param([int]$Port = 8083)
$c = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if (-not $c) { "coach not running"; exit 0 }
foreach ($p in @($c.OwningProcess | Sort-Object -Unique)) {
  $proc = Get-Process -Id $p -ErrorAction SilentlyContinue
  if ($proc -and $proc.ProcessName -eq "llama-server") { Stop-Process -Id $p -Force; "stopped llama-server pid $p" }
  else { "pid $p on $Port is not llama-server ($($proc.ProcessName)); left alone"; exit 5 }
}
