$files = Get-ChildItem -Path 'C:\models\prompt-coach\qwen3.5-4b' -Recurse -Force | Where-Object { -not $_.PSIsContainer }
$total = 0
foreach ($f in $files) {
  try { $s = [IO.File]::Open($f.FullName,'Open','Read','ReadWrite'); $len = $s.Length; $s.Close() } catch { $len = -1 }
  $total += [Math]::Max($len,0)
  Write-Output ("{0} {1}" -f $f.Name, $len)
}
Write-Output ("TOTAL {0}" -f $total)
Write-Output ("NOW {0}" -f (Get-Date -Format 'HH:mm:ss'))
