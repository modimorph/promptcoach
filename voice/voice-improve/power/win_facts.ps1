$ErrorActionPreference = 'SilentlyContinue'
function Short($cl) {
  if (-not $cl) { return '' }
  $m = [regex]::Matches($cl, '[^\s"'']+\.(py|ps1|sh|gguf|exe)\b')
  $names = @()
  foreach ($x in $m) { $names += (Split-Path -Leaf $x.Value) }
  return (($names | Select-Object -Unique) -join ' ')
}
$out = [ordered]@{}
$out.now = (Get-Date).ToString('o')
$out.tasks_running = @(Get-ScheduledTask | Where-Object { $_.TaskPath -eq '\' -and $_.State -eq 'Running' } | ForEach-Object { $_.TaskName })
$procs = @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='pythonw.exe' OR Name='llama-server.exe' OR Name='sshd.exe' OR Name='ffmpeg.exe' OR Name='blender.exe'")
$out.procs = @($procs | ForEach-Object { [ordered]@{ name = $_.Name; pid = $_.ProcessId; ppid = $_.ParentProcessId;
  short = (Short $_.CommandLine); started = $(if ($_.CreationDate) { $_.CreationDate.ToString('o') } else { '' }) } })
$smi = & nvidia-smi --query-gpu=memory.used,utilization.gpu --format=csv,noheader,nounits 2>$null
$out.gpu = "$smi".Trim()
$cs = Get-CimInstance Win32_ComputerSystem
$out.console_user = "$($cs.UserName)"
$out.logonui = @(Get-Process LogonUI -ErrorAction SilentlyContinue).Count
$sshdIds = @($procs | Where-Object { $_.Name -eq 'sshd.exe' } | ForEach-Object { $_.ProcessId })
$kids = @(Get-CimInstance Win32_Process | Where-Object { $sshdIds -contains $_.ParentProcessId -and $_.Name -ne 'sshd.exe' })
$out.ssh_children = @($kids | ForEach-Object { [ordered]@{ name = $_.Name; pid = $_.ProcessId; started = $(if ($_.CreationDate) { $_.CreationDate.ToString('o') } else { '' }) } })
try {
  $since = (Get-Date).AddMinutes(-10)
  $ev = @(Get-WinEvent -FilterHashtable @{ LogName = 'OpenSSH/Operational'; StartTime = $since } -ErrorAction Stop |
          Where-Object { $_.Message -match '^Accepted ' })
  $out.ssh_accepts_10m = $ev.Count
  $out.ssh_log = 'ok'
} catch {
  if ($_.Exception.Message -match 'No events were found') { $out.ssh_accepts_10m = 0; $out.ssh_log = 'ok' }
  else { $out.ssh_accepts_10m = -1; $out.ssh_log = 'unreadable: ' + $_.Exception.GetType().Name }
}
$out | ConvertTo-Json -Depth 4 -Compress
