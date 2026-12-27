param([string]$Model, [string]$Flags = "", [switch]$Rollback, [int]$Drain = 30)
$ErrorActionPreference = "Continue"
$S = "C:\cluster\prompt-coach\serve"
$log = "C:\cluster\logs\coach-bluegreen.log"
function Log($m) { "$(Get-Date -Format s) $m" | Out-File -Append -Encoding ascii $log; $m }
$slots = @{ a = 8086; b = 8087 }
$arms = Get-Content -Raw -LiteralPath "$S\arms.json" | ConvertFrom-Json
$live = if ($arms.upstream -match ':(\d+)$') { [int]$Matches[1] } else { 0 }
if ($live -eq 8086) { $old = "a"; $new = "b" } elseif ($live -eq 8087) { $old = "b"; $new = "a" } else { $old = "none"; $new = "a" }
$np = $slots[$new]
function Abort($rc, $m) {
  Log $m
  schtasks /end /tn "cluster-coach-slot-$new" 2>&1 | Out-Null
  & "$S\coach-stop.ps1" -Port $np | Out-Null
  Remove-Item "$S\swap.lock" -ErrorAction SilentlyContinue
  exit $rc
}
Set-Content -Encoding ascii "$S\swap.lock" (Get-Date -Format s)
if ($Rollback) {
  $prev = "$S\arm-slot-$new.txt.prev"
  if (-not (Test-Path $prev)) { Log "rollback: no $prev"; Remove-Item "$S\swap.lock"; exit 3 }
  Copy-Item $prev "$S\arm-slot-$new.txt" -Force
} else {
  if (-not (Test-Path -LiteralPath $Model)) { Log "model missing: $Model"; Remove-Item "$S\swap.lock"; exit 3 }
  if (Test-Path "$S\arm-slot-$new.txt") { Copy-Item "$S\arm-slot-$new.txt" "$S\arm-slot-$new.txt.prev" -Force }
  $txt = "$Model`r`n" + $(if ($Flags) { "$Flags`r`n" } else { "" })
  [IO.File]::WriteAllText("$S\arm-slot-$new.txt", $txt, [Text.Encoding]::ASCII)
}
Log "swap: live=$old($live) new=$new($np) model=$Model flags=$Flags"
schtasks /end /tn "cluster-coach-slot-$new" 2>&1 | Out-Null
& "$S\coach-stop.ps1" -Port $np | Out-Null
schtasks /run /tn "cluster-coach-slot-$new" | Out-Null
$ok = $false
for ($i = 0; $i -lt 90; $i++) {
  try { if ((Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:$np/health" -TimeoutSec 3).StatusCode -eq 200) { $ok = $true; break } } catch {}
  Start-Sleep -Seconds 2
}
if (-not $ok) { Abort 4 "spare :$np not healthy in 180 s" }
$body = '{"model":"coach","max_tokens":48,"temperature":0.2,"stream":false,"chat_template_kwargs":{"enable_thinking":false},"messages":[{"role":"system","content":"Rewrite the user''s text as a clearer, tighter prompt. Keep the meaning. Keep the language. Output only the rewrite."},{"role":"user","content":"pls fix the bug in my login page its broken"}]}'
$txt = ""
try { $r = Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:$np/v1/chat/completions" -ContentType "application/json" -Body $body -TimeoutSec 60; $txt = ("" + $r.choices[0].message.content).Trim() } catch { Log "rewrite error: $_" }
if (-not $txt) { Abort 5 "spare :$np gave an empty rewrite" }
$arms | Add-Member -NotePropertyName upstream -NotePropertyValue "http://127.0.0.1:$np" -Force
$tmp = "$S\arms.json.tmp"
[IO.File]::WriteAllText($tmp, ($arms | ConvertTo-Json -Depth 8), [Text.Encoding]::ASCII)
Move-Item -Force $tmp "$S\arms.json"
Set-Content -Encoding ascii "$S\live-slot.txt" $new
Start-Sleep -Seconds 1
try { $h = Invoke-RestMethod "http://127.0.0.1:8085/health" -TimeoutSec 5; Log "proxy health after flip: $($h.status)" } catch { Log "proxy health after flip failed: $_"; Remove-Item "$S\swap.lock" -ErrorAction SilentlyContinue; exit 6 }
Log "flipped to :$np; draining $Drain s"
Start-Sleep -Seconds $Drain
if ($old -ne "none") { schtasks /end /tn "cluster-coach-slot-$old" | Out-Null; & "$S\coach-stop.ps1" -Port $slots[$old] | Out-Null }
Remove-Item "$S\swap.lock" -ErrorAction SilentlyContinue
Log "done: live slot $new :$np"
exit 0
