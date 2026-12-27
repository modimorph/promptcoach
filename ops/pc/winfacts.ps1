function KV([string]$k, [string]$v) { $k + '=' + $v }
KV 'QUANTIZE_EXE' ([string](Test-Path 'C:\cluster\llama.cpp\llama-quantize.exe'))
KV 'SERVER_EXE' ([string](Test-Path 'C:\cluster\llama.cpp\llama-server.exe'))
KV 'STOP_WRITER_PS1' ([string](Test-Path 'C:\cluster\stop-writer.ps1'))
$t = schtasks /query /tn cluster-writer 2>$null
KV 'TASK_CLUSTER_WRITER' ([string]($LASTEXITCODE -eq 0))
KV 'DL_DONE' ([string](Test-Path 'C:\models\prompt-coach\qwen3.5-4b\DONE.txt'))
$d = Get-PSDrive C
KV 'C_FREE_GB' ([string][math]::Round($d.Free / 1GB))
$g = & nvidia-smi --query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader,nounits 2>$null
KV 'NVSMI_WIN' ([string]$g).Replace(' ', '')
