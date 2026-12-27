$d='C:\cluster\prompt-coach\reservations'
if ((Test-Path "$d\prompt-coach.json.aside-20261122") -and -not (Test-Path "$d\prompt-coach.json")) { Rename-Item "$d\prompt-coach.json.aside-20261122" 'prompt-coach.json'; "restored" } else { "nothing to do" }
