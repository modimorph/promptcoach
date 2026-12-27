Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'powershell.exe' -and $_.CommandLine -like '*pc-coach-dl.ps1*' } | ForEach-Object { 'kill ps ' + $_.ProcessId; Stop-Process -Id $_.ProcessId -Force }
Get-CimInstance Win32_Process | Where-Object { $_.Name -eq 'curl.exe' } | ForEach-Object { 'kill curl ' + $_.ProcessId; Stop-Process -Id $_.ProcessId -Force }
