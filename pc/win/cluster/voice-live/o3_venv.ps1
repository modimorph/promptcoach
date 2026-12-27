$ErrorActionPreference = "Continue"
$r = (Get-NetRoute -DestinationPrefix 0.0.0.0/0 | Sort RouteMetric | Select -First 1).InterfaceAlias
if ($r -ne "Ethernet" -and $r -ne "Wi-Fi 6") { "ABORT route=$r"; exit 1 }
$uv = "C:\Users\user\.local\bin\uv.exe"
Set-Location C:\cluster\voice-live
if (-not (Test-Path venv\Scripts\python.exe)) { & $uv venv --python 3.12 venv 2>&1 | Out-String }
& $uv pip install --python venv\Scripts\python.exe --index-url https://download.pytorch.org/whl/cpu "torch==2.8.0" 2>&1 | Select -Last 3 | Out-String
& $uv pip install --python venv\Scripts\python.exe "pocket-tts==4.0.1" "uvicorn==0.54.0" "fastapi==0.150.0" "websockets==17.3" 2>&1 | Select -Last 3 | Out-String
& venv\Scripts\python.exe -c "import torch, pocket_tts, uvicorn, websockets; print('ok', torch.__version__)"
