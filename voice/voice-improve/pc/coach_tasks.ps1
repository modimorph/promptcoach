param(
  [Parameter(Mandatory=$true)][ValidateSet("status","disable","enable","make-test","remove-test")][string]$Action,
  [string]$Suffix = "",
  [switch]$LeadGo
)
$names = @("cluster-coach-nightly", "cluster-coach-asr")
$isTest = $Suffix -like "-test*"

if ($Suffix -ne "" -and -not $isTest) { Write-Output "refused: -Suffix must start with -test"; exit 2 }
if ($Action -eq "disable" -and $Suffix -eq "" -and -not $LeadGo) {
  Write-Output "refused: disabling the real coach tasks needs -LeadGo (the lead's go)"; exit 2
}
if (($Action -eq "make-test" -or $Action -eq "remove-test") -and -not $isTest) {
  Write-Output "refused: $Action works only on copy-named test tasks (-Suffix -test)"; exit 2
}

$fail = 0
foreach ($n in $names) {
  $t = "$n$Suffix"
  switch ($Action) {
    "status" {
      $out = schtasks /query /tn $t /v /fo LIST 2>&1
      if ($LASTEXITCODE -ne 0) { Write-Output "$t : not found"; $fail = 1; continue }
      $out | Select-String -Pattern "^(TaskName|Status|Scheduled Task State|Next Run Time|Last Run Time|Last Result):" | ForEach-Object { $_.Line }
    }
    "disable" { schtasks /change /tn $t /disable; if ($LASTEXITCODE -ne 0) { $fail = 1 } }
    "enable"  { schtasks /change /tn $t /enable;  if ($LASTEXITCODE -ne 0) { $fail = 1 } }
    "make-test" {
      $act = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c exit 0"
      $trg = New-ScheduledTaskTrigger -Once -At ((Get-Date).AddYears(3))
      try {
        Register-ScheduledTask -TaskName $t -Action $act -Trigger $trg -Description "V3b-1 round-trip test copy of $n (harmless)" -Force -ErrorAction Stop | Out-Null
        Write-Output "$t : created"
      } catch { Write-Output "$t : create failed ($($_.Exception.GetType().Name))"; $fail = 1 }
    }
    "remove-test" { schtasks /delete /tn $t /f; if ($LASTEXITCODE -ne 0) { $fail = 1 } }
  }
}
exit $fail
