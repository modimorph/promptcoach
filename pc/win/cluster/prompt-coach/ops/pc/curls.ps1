Get-CimInstance Win32_Process | Where-Object { $_.Name -eq "curl.exe" } | ForEach-Object { "{0} {1}" -f $_.ProcessId, $_.CommandLine.Substring(0, [Math]::Min(220, $_.CommandLine.Length)) }
