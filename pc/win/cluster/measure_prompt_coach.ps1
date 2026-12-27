$dir = 'C:\models\prompt-coach\qwen3.5-4b'
Get-ChildItem -Path $dir -Force | ForEach-Object {
  try {
    $fs = [IO.File]::Open($_.FullName,'Open','Read','ReadWrite')
    $len = $fs.Length; $fs.Close()
    Write-Output ("{0} {1}" -f $_.Name, $len)
  } catch { Write-Output ("{0} ERR" -f $_.Name) }
}
Write-Output ("NOW " + (Get-Date -Format 'HH:mm:ss'))
