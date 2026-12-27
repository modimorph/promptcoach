param([string]$Arch, [string]$Cfg)
$dir = "C:\cluster\prompt-coach\serve\lora"
New-Item -ItemType Directory -Force -Path $dir | Out-Null
foreach ($n in @("a", "b")) {
  $out = "$dir\$Arch-$n.gguf"
  if (Test-Path -LiteralPath $out) { "exists $out"; continue }
  & "C:\Program Files\WSL\wsl.exe" -d Ubuntu-24.04 -- python3 /mnt/c/cluster/prompt-coach/serve/make_dummy_lora.py --config "/mnt/c/cluster/prompt-coach/serve/$Cfg" --arch $Arch --out "/mnt/c/cluster/prompt-coach/serve/lora/$Arch-$n.gguf"
}
