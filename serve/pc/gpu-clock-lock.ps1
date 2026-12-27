param([int]$Min = 1500, [int]$Max = 3135)
$log = "C:\cluster\logs\gpu-clock.log"
$o = & nvidia-smi -lgc "$Min,$Max" 2>&1 | Out-String
"$(Get-Date -Format s) lgc $Min,$Max -> $($o.Trim())" | Out-File -Append -Encoding ascii $log
$o.Trim()
