Get-CimInstance Win32_Process | Where-Object { $_.Name -match "llama|python|comfy" } | ForEach-Object { "{0} {1} {2}" -f $_.ProcessId, $_.CreationDate, $_.CommandLine.Substring(0, [Math]::Min(200, $_.CommandLine.Length)) }
nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader
