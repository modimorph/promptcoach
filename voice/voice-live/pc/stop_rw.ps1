schtasks /end /tn voice-live-rw | Out-Null
Get-NetTCPConnection -LocalPort 18097 -State Listen -ErrorAction SilentlyContinue | % { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
"voice-live-rw stopped"
