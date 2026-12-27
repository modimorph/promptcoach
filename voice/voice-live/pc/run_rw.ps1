$root = "C:\cluster\voice-live"
$cfg = Join-Path $root "rw_model.txt"
if (-not (Test-Path $cfg)) { Set-Content $cfg "C:\models\prompt-coach\qwen3.5-4b\gguf\Qwen3.5-4B-Q4_K_M.gguf" }
while ($true) {
  $m = (Get-Content $cfg -TotalCount 1).Trim()
  Add-Content "$root\logs\rw_server.log" ("{0} start {1}" -f (Get-Date -Format s), $m)
  & "C:\cluster\llama.cpp\llama-server.exe" -m $m --host 127.0.0.1 --port 18097 -a voice-rw -ngl 99 -c 4096 -np 1 -fa on --jinja --reasoning-budget 0 --metrics --no-webui *>> "$root\logs\rw_server.log"
  Add-Content "$root\logs\rw_server.log" ("{0} exit {1}" -f (Get-Date -Format s), $LASTEXITCODE)
  Start-Sleep 3
}
