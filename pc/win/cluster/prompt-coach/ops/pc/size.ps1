Get-ChildItem C:\models\prompt-coach\qwen3.5-4b -Recurse -File | ForEach-Object { $s = [IO.File]::Open($_.FullName, 'Open', 'Read', 'ReadWrite'); '{0} {1:N0}' -f $_.Name, $s.Length; $s.Close() }
