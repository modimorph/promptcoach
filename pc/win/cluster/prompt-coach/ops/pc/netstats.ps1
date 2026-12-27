Get-NetAdapterStatistics | Where-Object { $_.Name -in @('Wi-Fi 6','Ethernet','Wi-Fi') } | ForEach-Object { $_.Name + ' ' + $_.ReceivedBytes }
Get-Content C:\cluster\logs\pc-coach-dl.log -Tail 4
