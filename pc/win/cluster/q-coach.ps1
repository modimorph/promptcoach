Get-CimInstance Win32_Process -Filter "Name='llama-server.exe'" | % { "PID $($_.ProcessId): $($_.CommandLine)" }
foreach($t in 'cluster-coach-slot-a','cluster-coach-slot-b','cluster-coach-proxy','cluster-coach-watchdog'){ "== $t"; schtasks /query /tn $t /xml | Select-String -Pattern '<Command>|<Arguments>|<WorkingDirectory>|<UserId>|<LogonType>' }
Get-ChildItem C:\cluster\coach* -EA SilentlyContinue | select -First 20 FullName
