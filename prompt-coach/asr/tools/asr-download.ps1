$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
trap { Add-Content -Path 'C:\cluster\asr-download.log' -Encoding UTF8 -Value ('ERROR ' + $_.Exception.Message); exit 9 }
$log = 'C:\cluster\asr-download.log'
function L($m){ Add-Content -Path $log -Encoding UTF8 -Value ((Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + ' ' + $m) }
$def = (Get-NetRoute -DestinationPrefix 0.0.0.0/0 | Sort-Object RouteMetric | Select-Object -First 1).InterfaceAlias
if ($def -ne 'Ethernet' -and $def -ne 'Wi-Fi 6') { L "ABORT default route is '$def' (not home network)"; exit 2 }
$hs0 = (Get-NetAdapterStatistics -Name 'Wi-Fi' -ErrorAction SilentlyContinue).ReceivedBytes
L "START default route=$def hotspot-adapter-rx=$hs0"
$root = 'C:\models\asr'
function Get-HF($type, $repo, $dest){
  $api = "https://huggingface.co/api/" + $type + "s/" + $repo + "?blobs=true"
  $raw = (& curl.exe -sS -L $api 2>&1 | Out-String)
  $j = $raw | ConvertFrom-Json
  if(-not $j.siblings){ L ('NO SIBLINGS ' + $repo + ' raw=' + $raw.Substring(0,[Math]::Min(300,$raw.Length))); exit 5 }
  New-Item -ItemType Directory -Force -Path $dest | Out-Null
  Set-Content -Path (Join-Path $dest 'REVISION.txt') -Value "$repo $($j.sha)"
  foreach($s in $j.siblings){
    $rel = $s.rfilename
    $out = Join-Path $dest ($rel -replace '/','\')
    New-Item -ItemType Directory -Force -Path (Split-Path $out) | Out-Null
    $want = [int64]$s.size
    if(Test-Path $out){ $have = (New-Object IO.FileInfo $out).Length; if($have -eq $want -and $want -gt 0){ continue } }
    $pre = if($type -eq 'model'){''} else {'datasets/'}
    $url = "https://huggingface.co/" + $pre + $repo + "/resolve/main/" + $rel
    & curl.exe -sS -L -C - --retry 5 --retry-all-errors -o $out $url
    if($LASTEXITCODE -ne 0){ L "FAIL $repo/$rel curl=$LASTEXITCODE"; exit 3 }
    $fs = [IO.File]::Open($out,'Open','Read','ReadWrite'); $got=$fs.Length; $fs.Close()
    if($want -gt 0 -and $got -ne $want){ L "SIZE MISMATCH $repo/$rel got=$got want=$want"; exit 4 }
  }
  L "DONE $repo"
}
Get-HF 'model'   'Qwen/Qwen3-ASR-1.7B-hf'                    "$root\qwen3-asr-1.7b-hf"
Get-HF 'model'   'Musci-research/Musci-ASR-qwen-1019-hf'     "$root\musci-asr-qwen-1019-hf"
Get-HF 'dataset' 'ArtificialAnalysis/Earnings22-Cleaned-AA'  "$root\eval\earnings22-cleaned-aa"
Get-HF 'dataset' 'hey-lemon/streaming-dictation-asr'         "$root\eval\streaming-dictation-asr"
Get-HF 'dataset' 'VoiceArena/Dictation_Dataset'              "$root\eval\voicearena-dictation"
Get-HF 'dataset' 'ArtificialAnalysis/VoxPopuli-Cleaned-AA'   "$root\eval\voxpopuli-cleaned-aa"
$ls = "$root\eval\librispeech\test-clean.tar.gz"
New-Item -ItemType Directory -Force -Path (Split-Path $ls) | Out-Null
& curl.exe -sS -L -C - --retry 5 --retry-all-errors -o $ls https://www.openslr.org/resources/12/test-clean.tar.gz
if($LASTEXITCODE -ne 0){ L "FAIL librispeech curl=$LASTEXITCODE"; exit 3 }
$d2 = (Get-NetRoute -DestinationPrefix 0.0.0.0/0 | Sort-Object RouteMetric | Select-Object -First 1).InterfaceAlias
$hs1 = (Get-NetAdapterStatistics -Name 'Wi-Fi' -ErrorAction SilentlyContinue).ReceivedBytes
L "ALL DONE default route=$d2 hotspot-adapter-rx delta=$($hs1-$hs0)"
