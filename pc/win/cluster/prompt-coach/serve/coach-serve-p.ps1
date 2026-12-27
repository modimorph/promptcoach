param([string]$ArmFile = "C:\cluster\prompt-coach\serve\arm-default.txt", [int]$Port = 8083, [string]$Alias = "coach")
$ErrorActionPreference = "Stop"
$exe = "C:\cluster\llama.cpp\llama-server.exe"
$log = "C:\cluster\logs\coach-serve.log"
$lines = @(Get-Content -LiteralPath $ArmFile | Where-Object { $_.Trim() -ne "" })
$model = $lines[0].Trim()
$flags = ""
if ($lines.Count -ge 2) { $flags = $lines[1].Trim() }
foreach ($l in $lines) {
  if ($l -like "ENV *") {
    $kv = $l.Substring(4).Split("=", 2)
    [Environment]::SetEnvironmentVariable($kv[0], $kv[1], "Process")
  }
}
if (-not (Test-Path -LiteralPath $model)) { "$(Get-Date -Format s) model missing: $model" | Out-File -Append -Encoding ascii $log; exit 3 }
$busy = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($busy) { "$(Get-Date -Format s) port $Port busy (pid $($busy.OwningProcess)); not starting" | Out-File -Append -Encoding ascii $log; exit 4 }
$base = "-m `"$model`" --host 0.0.0.0 --port $Port -a $Alias -ngl 99 -c 4096 -np 1 -fa on --jinja --reasoning-budget 0 --metrics"
$cmd = "& `"$exe`" $base $flags"
"$(Get-Date -Format s) start: $cmd" | Out-File -Append -Encoding ascii $log
$ErrorActionPreference = "Continue"
Invoke-Expression "$cmd 2>&1" | ForEach-Object { "$_" } | Out-File -Append -Encoding ascii $log
