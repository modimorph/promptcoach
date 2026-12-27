param([int]$Port = 8085)
$ErrorActionPreference = "Continue"
schtasks /end /tn cluster-coach-serve 2>&1 | Out-Null
& "$PSScriptRoot\coach-stop.ps1" -Port $Port
for ($i = 0; $i -lt 20; $i++) {
  if (-not (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)) { break }
  Start-Sleep -Milliseconds 500
}
if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) { "port $Port still busy"; exit 4 }
schtasks /run /tn cluster-coach-serve
if ($LASTEXITCODE) { exit 5 }
exit 0
