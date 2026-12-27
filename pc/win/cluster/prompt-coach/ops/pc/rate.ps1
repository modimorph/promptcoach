function S { Get-NetAdapterStatistics | Where-Object { $_.Name -in @('Wi-Fi 6','Ethernet','Wi-Fi') } | ForEach-Object { @{ $_.Name = $_.ReceivedBytes } } }
$a = Get-NetAdapterStatistics -Name 'Ethernet'; $w = Get-NetAdapterStatistics -Name 'Wi-Fi 6'; $h = Get-NetAdapterStatistics -Name 'Wi-Fi'
Start-Sleep 20
$a2 = Get-NetAdapterStatistics -Name 'Ethernet'; $w2 = Get-NetAdapterStatistics -Name 'Wi-Fi 6'; $h2 = Get-NetAdapterStatistics -Name 'Wi-Fi'
'Ethernet MBps ' + [math]::Round(($a2.ReceivedBytes - $a.ReceivedBytes) / 20 / 1MB, 2)
'Wi-Fi 6 MBps ' + [math]::Round(($w2.ReceivedBytes - $w.ReceivedBytes) / 20 / 1MB, 2)
'Hotspot Wi-Fi bytes ' + ($h2.ReceivedBytes - $h.ReceivedBytes)
Get-Content C:\cluster\logs\pc-coach-dl.log -Tail 3
