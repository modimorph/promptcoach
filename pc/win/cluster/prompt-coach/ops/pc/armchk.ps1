Get-Content C:\cluster\prompt-coach\serve\arm-default.txt
Select-String -Path C:\cluster\logs\pc-coach-dl.log -Pattern "ok Qwen3.5-4B-Q4_K_M.gguf" | Select-Object -Last 1 | ForEach-Object { $_.Line }
