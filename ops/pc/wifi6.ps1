function Get-HomeIP {
    $homeProfile = 'TurkTelekom_T6B09'
    $w6 = Get-NetAdapter -Name 'Wi-Fi 6' -ErrorAction SilentlyContinue
    $w6hop = $null
    if ($w6 -and $w6.Status -eq 'Up') { $w6hop = (Get-NetRoute -DestinationPrefix '0.0.0.0/0' -InterfaceIndex $w6.ifIndex -ErrorAction SilentlyContinue | Select-Object -First 1).NextHop }
    foreach ($name in @('Ethernet', 'Wi-Fi 6')) {
        if ($name -eq 'Wi-Fi') { continue }
        $ad = Get-NetAdapter -Name $name -ErrorAction SilentlyContinue
        if ($null -eq $ad -or $ad.Status -ne 'Up') { continue }
        $r = Get-NetRoute -DestinationPrefix '0.0.0.0/0' -InterfaceIndex $ad.ifIndex -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($null -eq $r) { continue }
        if ($name -eq 'Ethernet') {
            $prof = (Get-NetConnectionProfile -InterfaceIndex $ad.ifIndex -ErrorAction SilentlyContinue).Name
            if (-not (($w6hop -and $r.NextHop -eq $w6hop) -or $prof -eq $homeProfile)) { continue }
        }
        $ip = (Get-NetIPAddress -InterfaceIndex $ad.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | Select-Object -First 1).IPAddress
        if ($ip) { return @($name, $ip) }
    }
    return $null
}

$h = Get-HomeIP
if ($h) { 'WIFI6 ' + $h[1] + ' ' + $h[0] } else { 'NOT none' }
$routes = Get-NetRoute -DestinationPrefix '0.0.0.0/0' -ErrorAction SilentlyContinue
$best = $routes | ForEach-Object {
    $ifm = (Get-NetIPInterface -InterfaceIndex $_.InterfaceIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue).InterfaceMetric
    [pscustomobject]@{ Alias = $_.InterfaceAlias; Total = ([int]$_.RouteMetric + [int]$ifm) }
} | Sort-Object Total | Select-Object -First 1
if ($null -eq $best) { 'DEFAULT none'; 'DEFAULT_HOME no' } else {
    'DEFAULT ' + $best.Alias
    $okHome = $false
    if ($best.Alias -eq 'Wi-Fi 6') { $okHome = $true }
    if ($best.Alias -eq 'Ethernet' -and $h -and $h[0] -eq 'Ethernet') { $okHome = $true }
    if ($okHome) { 'DEFAULT_HOME yes' } else { 'DEFAULT_HOME no' }
}
