$ErrorActionPreference = "Continue"
$S = "C:\cluster\prompt-coach\serve"
$log = "C:\cluster\logs\coach-proxy-launch.log"
$out = "C:\cluster\logs\coach-proxy-8085.log"
$cands = @("C:\cluster\comfyui\venv\Scripts\python.exe", "C:\cluster\comfyui\python_embeded\python.exe", "C:\cluster\comfyui\.venv\Scripts\python.exe")
$py = $cands | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $py) { foreach ($n in @("python", "py")) { $c = Get-Command $n -ErrorAction SilentlyContinue; if ($c -and $c.Source -notmatch "WindowsApps") { $py = $c.Source; break } } }
if (-not $py) { "$(Get-Date -Format s) no Windows python found" | Out-File -Append -Encoding ascii $log; exit 3 }
if (Get-NetTCPConnection -LocalPort 8085 -State Listen -ErrorAction SilentlyContinue) { "$(Get-Date -Format s) :8085 busy" | Out-File -Append -Encoding ascii $log; exit 4 }
"$(Get-Date -Format s) start proxy with $py" | Out-File -Append -Encoding ascii $log
& $py "$S\proxy\coach_proxy.py" --listen 0.0.0.0:8085 --upstream http://127.0.0.1:8086 --arms "$S\arms.json" --slots "http://127.0.0.1:8086,http://127.0.0.1:8087" --standby-off-file "$S\standby-off.flag" 2>&1 | ForEach-Object { "$_" } | Out-File -Append -Encoding ascii $out
