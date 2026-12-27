$log = "C:\cluster\logs\gpu-clock.log"
$o = & nvidia-smi -rgc 2>&1 | Out-String
"$(Get-Date -Format s) rgc -> $($o.Trim())" | Out-File -Append -Encoding ascii $log
$o.Trim()
