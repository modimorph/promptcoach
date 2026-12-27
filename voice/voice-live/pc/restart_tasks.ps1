schtasks /end /tn voice-live-tts | Out-Null
schtasks /end /tn voice-live-fwd | Out-Null
& "C:\Program Files\WSL\wsl.exe" -d Ubuntu-24.04 -- bash -c "pkill -f run_tts.sh; pkill -f vl_tts_server.py; true"
Get-CimInstance Win32_Process -Filter "Name='python.exe'" | ? { $_.CommandLine -match 'tcp_fwd.py' } | % { Stop-Process -Id $_.ProcessId -Force }
Start-Sleep 1
schtasks /run /tn voice-live-tts | Out-Null
schtasks /run /tn voice-live-fwd | Out-Null
"restarted"
