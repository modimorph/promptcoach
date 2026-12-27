$ErrorActionPreference = 'Continue'
netsh wlan show interfaces | Select-String -Pattern 'Name|State|SSID|Radio type|Channel|Receive rate|Transmit rate|Signal|Band' | ForEach-Object { $_.Line.Trim() }
function Rx { (Get-NetAdapterStatistics -Name 'Wi-Fi 6').ReceivedBytes }
$ip = (Get-NetIPAddress -InterfaceAlias 'Wi-Fi 6' -AddressFamily IPv4 | Select-Object -First 1).IPAddress
$a = Rx; Start-Sleep 20; $b = Rx
'BASELINE_MBps ' + [math]::Round(($b - $a) / 20 / 1MB, 2)
$url = 'https://huggingface.co/Qwen/Qwen3.5-4B/resolve/main/model.safetensors-00002-of-00002.safetensors'
$ps = @()
for ($i = 0; $i -lt 6; $i++) {
  $s = [int64]$i * 200MB; $e = $s + 200MB - 1
  $ps += Start-Process -FilePath curl.exe -ArgumentList @('-sL', '--interface', $ip, '-r', ($s.ToString() + '-' + $e.ToString()), '-o', 'NUL', $url) -PassThru -WindowStyle Hidden
}
Start-Sleep 8; $a = Rx; Start-Sleep 25; $b = Rx
'PLUS6_MBps ' + [math]::Round(($b - $a) / 25 / 1MB, 2)
$ps | ForEach-Object { try { Stop-Process -Id $_.Id -Force -ErrorAction SilentlyContinue } catch {} }
