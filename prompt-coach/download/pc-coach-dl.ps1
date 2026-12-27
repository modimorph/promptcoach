$ErrorActionPreference = 'Stop'
$Name   = 'qwen3.5-4b'
$Root   = 'C:\models\prompt-coach\' + $Name
$LogDir = 'C:\cluster\logs'
$Log    = $LogDir + '\pc-coach-dl.log'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
function Say([string]$m) { Add-Content -Path $Log -Encoding ASCII -Value ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' ' + $m) }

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
function Test-HomeWifi {
    $h = Get-HomeIP
    if ($null -eq $h) { Say 'ABORT no home adapter (Ethernet on the home router or Wi-Fi 6) is Up; hotspot "Wi-Fi" is never used'; return $null }
    if ($script:lastHome -ne $h[0]) { Say ('home adapter ' + $h[0] + ' ' + $h[1]); $script:lastHome = $h[0] }
    return $h[1]
}

$queue = @'
Qwen/Qwen3.5-4B|LICENSE|11544||hf
Qwen/Qwen3.5-4B|chat_template.jinja|7756||hf
Qwen/Qwen3.5-4B|config.json|3161||hf
Qwen/Qwen3.5-4B|merges.txt|3353259||hf
Qwen/Qwen3.5-4B|model.safetensors-00001-of-00002.safetensors|5329398688|26a93f066e1916adb13453dae5a0c707c0fbc71299ed98779571a907b8e74c61|hf
Qwen/Qwen3.5-4B|model.safetensors-00002-of-00002.safetensors|3990429408|cb544bd9bfae93dc59b0f22b292f5933573854a7f9b97835c67060d7d910e188|hf
Qwen/Qwen3.5-4B|model.safetensors.index.json|76196||hf
Qwen/Qwen3.5-4B|preprocessor_config.json|390||hf
Qwen/Qwen3.5-4B|tokenizer.json|12807982|5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42|hf
Qwen/Qwen3.5-4B|tokenizer_config.json|16710||hf
Qwen/Qwen3.5-4B|video_preprocessor_config.json|385||hf
Qwen/Qwen3.5-4B|vocab.json|6722759||hf
unsloth/Qwen3.5-4B-GGUF|Qwen3.5-4B-Q4_K_M.gguf|2740937888|00fe7986ff5f6b463e62455821146049db6f9313603938a70800d1fb69ef11a4|gguf
'@

$ip = Test-HomeWifi
if ($null -eq $ip) { exit 2 }
Say ('start, Wi-Fi 6 address ' + $ip)
$total = 0

foreach ($line in ($queue -split "`n")) {
    $line = $line.Trim()
    if ($line -eq '') { continue }
    $f = $line.Split('|')
    $repo = $f[0]; $file = $f[1]; $size = [int64]$f[2]; $sha = $f[3]; $sub = $f[4]
    $dir = $Root + '\' + $sub
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $dest = $dir + '\' + $file
    $url = 'https://huggingface.co/' + $repo + '/resolve/main/' + $file
    $ok = $false
    for ($try = 1; $try -le 5 -and -not $ok; $try++) {
        $ip = Test-HomeWifi
        if ($null -eq $ip) { exit 2 }
        $have = 0
        if (Test-Path $dest) { $have = (New-Object System.IO.FileInfo $dest).Length }
        if ($have -ne $size) {
            Say ('get ' + $file + ' try ' + $try + ' have ' + $have + ' of ' + $size)
            & curl.exe -L -C - --retry 5 --retry-all-errors --speed-limit 20000 --speed-time 90 --interface $ip -sS -o $dest $url 2>&1 | ForEach-Object { Say ('curl: ' + $_) }
        }
        $stream = [IO.File]::Open($dest, 'Open', 'Read', 'ReadWrite'); $have = $stream.Length; $stream.Close()
        if ($have -ne $size) { Say ('size mismatch ' + $file + ' ' + $have + ' vs ' + $size); continue }
        if ($sha -ne '') {
            $h = (Get-FileHash -Algorithm SHA256 -Path $dest).Hash.ToLower()
            if ($h -ne $sha.ToLower()) { Say ('SHA mismatch ' + $file + ' got ' + $h + ' want ' + $sha + ', deleting'); Remove-Item $dest -Force; continue }
        }
        $ok = $true
    }
    if (-not $ok) { Say ('FAILED ' + $file); exit 1 }
    $total += $size
    Say ('ok ' + $file + ' ' + $size)
}
Set-Content -Path ($Root + '\DONE.txt') -Encoding ASCII -Value ('done ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' bytes ' + $total)
Say ('DONE ' + $total + ' bytes')
