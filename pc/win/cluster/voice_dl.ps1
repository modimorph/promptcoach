$ErrorActionPreference = 'Continue'
New-Item -ItemType Directory -Force -Path C:\cluster\logs | Out-Null
$log = "C:\cluster\logs\voice-dl.log"
function L($m) { Add-Content $log "$(Get-Date -Format 'MM-dd HH:mm:ss') $m" }
$route = Get-NetRoute -DestinationPrefix 0.0.0.0/0 | Sort-Object { $_.RouteMetric + (Get-NetIPInterface -InterfaceIndex $_.ifIndex -AddressFamily IPv4).InterfaceMetric } | Select-Object -First 1
L "start; default route via $($route.InterfaceAlias)"
if (@("Wi-Fi 6","Ethernet") -notcontains $route.InterfaceAlias) { L "ABORT: not home network"; exit 1 }
$V = "C:\models\voice"; $HF = "https://huggingface.co"
$items = @(
 @("$HF/Plachta/Seed-VC/resolve/main/DiT_seed_v2_uvit_whisper_small_wavenet_bigvgan_pruned.pth", "$V\seedvc\DiT_seed_v2_uvit_whisper_small_wavenet_bigvgan_pruned.pth", 440312082, "8ec8841b20bb46df9f7e8e570a6946a4b87b940133c7f0e778487ff33841f720"),
 @("$HF/Plachta/Seed-VC/resolve/main/config_dit_mel_seed_uvit_whisper_small_wavenet.yml", "$V\seedvc\config_dit_mel_seed_uvit_whisper_small_wavenet.yml", 2289, "27a91ac41bdb41d0b6951c63642d791b4a70d60b9fc5550eb645f9ddcb3c94da"),
 @("$HF/funasr/campplus/resolve/main/campplus_cn_common.bin", "$V\seedvc\campplus\campplus_cn_common.bin", 28036335, "3388cf5fd3493c9ac9c69851d8e7a8badcfb4f3dc631020c4961371646d5ada8"),
 @("$HF/nvidia/bigvgan_v2_22khz_80band_256x/resolve/main/bigvgan_generator.pt", "$V\seedvc\bigvgan_v2_22khz_80band_256x\bigvgan_generator.pt", 449228171, "e95ba25972d3de0628d99cd156e9315a9c018899bf739988959ebe3544080ced"),
 @("$HF/nvidia/bigvgan_v2_22khz_80band_256x/resolve/main/config.json", "$V\seedvc\bigvgan_v2_22khz_80band_256x\config.json", 1405, "88a1f47acf747db0b21e97a389d838566147f7a5464583ff5c8d819d870f03ee"),
 @("$HF/openai/whisper-small/resolve/main/model.safetensors", "$V\seedvc\whisper-small\model.safetensors", 966995080, "1d7734884874f1a1513ed9aa760a4f8e97aaa02fd6d93a3a85d27b2ae9ca596b"),
 @("$HF/openai/whisper-small/resolve/main/config.json", "$V\seedvc\whisper-small\config.json", 1967, "e6a2b489da1b5aed65a8eb8d1e7466fa867ad5643a8bc138ba708bd56b2875c4"),
 @("$HF/openai/whisper-small/resolve/main/preprocessor_config.json", "$V\seedvc\whisper-small\preprocessor_config.json", 184990, "9b5cd03a36fbb8a627c64d98a5b5b126ead95a77720723944487311f0110b666"),
 @("$HF/Xiaobin-Rong/unipase/resolve/main/DeWavLM-Omni.pt", "$V\unipase\DeWavLM-Omni.pt", 1261992190, "16c94d05ff6ef2bdf08b0be2853826afda687c2d63c833382198db7682476689"),
 @("$HF/Xiaobin-Rong/unipase/resolve/main/Adapter.pt", "$V\unipase\Adapter.pt", 458130478, "3f3f9f8076e304bc740fef5496f91528ca9ea6be7f5a63deec71cdc33471c8c7"),
 @("$HF/Xiaobin-Rong/unipase/resolve/main/Vocoder_DWO-L1.pt", "$V\unipase\Vocoder_DWO-L1.pt", 454996467, "7595d48962c296bab2f7cb307f299acf5a02ec6a972d9ab7da3ed71b4a54a3d5"),
 @("$HF/Xiaobin-Rong/unipase/resolve/main/PostNet.pt", "$V\unipase\PostNet.pt", 11144698, "1bf950dd2432e3cd2ef7055226b259bb3ac3fba8d7ce1f5f2424581a3d19cf63"),
 @("$HF/Xiaobin-Rong/unipase/resolve/main/config.json", "$V\unipase\config.json", 29, "4c11a811af333dd8e93db110b08d1277623e906df549c8c8d5ecac9ffc633136"),
 @("$HF/YatharthS/LavaSR/resolve/main/enhancer_v2/pytorch_model.bin", "$V\lavasr\enhancer_v2\pytorch_model.bin", 56316591, "d100db961b2c125d77a52a12215c689e44cd9926a72f117513395b7e25e6de12"),
 @("$HF/YatharthS/LavaSR/resolve/main/enhancer_v2/config.yaml", "$V\lavasr\enhancer_v2\config.yaml", 526, "0d970f5cdc1913730c417b49e476bb09bb8b874583d113f71a7f10c8bb3a4b7d"),
 @("$HF/YatharthS/LavaSR/resolve/main/denoiser/denoiser.bin", "$V\lavasr\denoiser\denoiser.bin", 803042, "20556014835fe3ac4a2976a844ed12fc2a3aca79f92b89a4ad9991b8de15aed9"),
 @("$HF/YatharthS/LavaSR/resolve/main/config.json", "$V\lavasr\config.json", 91, "997f6ce7fbfc74abd5ac52ea8d05ebd1b65007bfb440dff5c93b43a3ecca760c"),
 @("$HF/sarulab-speech/sidon-v0.1/resolve/main/feature_extractor_cuda.pt", "$V\sidon\feature_extractor_cuda.pt", 795490336, "c3739c332da4ce00cc9019a328bcb19ee8f863ac5eb0b52386672772aab836ce"),
 @("$HF/sarulab-speech/sidon-v0.1/resolve/main/decoder_cuda.pt", "$V\sidon\decoder_cuda.pt", 209825094, "a789c71f54ca7db4b28becdc87c5e8b9260cb568cca462d502c54900db74a1cc"),
 @("$HF/facebook/w2v-bert-2.0/resolve/main/preprocessor_config.json", "$V\sidon\w2v-bert-2.0\preprocessor_config.json", 275, "8e6281aad64f97e40534135a59dcc5d33571efae376f2a25adf5551951897ab4"),
 @("$HF/alibabasglab/MossFormer2_SR_48K/resolve/main/last_best_checkpoint", "$V\clearervoice\MossFormer2_SR_48K\last_best_checkpoint", 52, "aed9187a1e758a1dd74175e1cde27e3c036b9f5c7f775f16b9460d3457506a35"),
 @("$HF/alibabasglab/MossFormer2_SR_48K/resolve/main/last_best_checkpoint_m.pt", "$V\clearervoice\MossFormer2_SR_48K\last_best_checkpoint_m.pt", 218471889, "6cbadb2b6b839e444bb65223c69eea162c8ad08f36e9d0a64144672c4095ab36"),
 @("$HF/alibabasglab/MossFormer2_SR_48K/resolve/main/last_best_checkpoint_g.pt", "$V\clearervoice\MossFormer2_SR_48K\last_best_checkpoint_g.pt", 220712702, "0bdd13c21466f5963d9d1f86a9d84fc6196868318fe22c6b0a750f041805adda"),
 @("https://raw.githubusercontent.com/microsoft/DNS-Challenge/master/DNSMOS/DNSMOS/sig_bak_ovr.onnx", "$V\dnsmos\DNSMOS\sig_bak_ovr.onnx", 1157965, "269fbebdb513aa23cddfbb593542ecc540284a91849ac50516870e1ac78f6edd"),
 @("https://raw.githubusercontent.com/microsoft/DNS-Challenge/master/DNSMOS/DNSMOS/model_v8.onnx", "$V\dnsmos\DNSMOS\model_v8.onnx", 224860, "9246480c58567bc6affd4200938e77eef49468c8bc7ed3776d109c07456f6e91"),
 @("$HF/balacoon/utmos/resolve/main/utmos.jit", "$V\utmos\utmos.jit", 413019495, "3080923f49ee69eb81ad875491eef94e533bf329d70e0cc37fa23745c464669d")
)
$fail = 0
foreach ($it in $items) {
  $url = $it[0]; $out = $it[1]; $size = $it[2]; $sha = $it[3]
  New-Item -ItemType Directory -Force -Path (Split-Path $out) | Out-Null
  if ((Test-Path $out) -and ((Get-Item $out).Length -eq $size)) { L "skip (size ok) $out"; continue }
  $ok = $false
  foreach ($try in 1..30) {
    & curl.exe -sS -L -C - --connect-timeout 30 --retry 5 --retry-all-errors --speed-limit 20000 --speed-time 90 -o "$out.part" $url 2>&1 | ForEach-Object { L "curl: $_" }
    $code = $LASTEXITCODE
    $have = if (Test-Path "$out.part") { (Get-Item "$out.part").Length } else { 0 }
    if ($code -eq 0 -and $have -eq $size) { $ok = $true; break }
    if ($have -gt $size) { L "oversize $have > $size, restart"; Remove-Item "$out.part" -Force }
    L "try $try ended (curl $code) at $have of $size; resume in 15 s"; Start-Sleep 15
  }
  if (-not $ok) { L "FAIL download $out"; $fail++; continue }
  $h = (Get-FileHash "$out.part" -Algorithm SHA256).Hash.ToLower()
  if ($h -ne $sha) { L "SHA256 MISMATCH $out got $h want $sha"; $fail++; continue }
  Move-Item -Force "$out.part" $out; L "OK $out $size bytes SHA-256 OK"
}
$C = "C:\models\voice\_code"; New-Item -ItemType Directory -Force -Path $C | Out-Null
$repos = @(@("https://github.com/Plachtaa/seed-vc.git","seed-vc"), @("https://github.com/xiaobin-rong/unipase.git","unipase"), @("https://github.com/ysharma3501/LavaSR.git","LavaSR"), @("https://github.com/sarulab-speech/Sidon.git","Sidon"), @("https://github.com/modelscope/ClearerVoice-Studio.git","ClearerVoice-Studio"))
foreach ($r in $repos) {
  $dest = "$C\$($r[1])"
  if (Test-Path "$dest\.git") { L "skip repo $($r[1])"; continue }
  foreach ($try in 1..3) {
    & git clone --depth 1 $r[0] $dest 2>&1 | ForEach-Object { L "git: $_" }
    if (Test-Path "$dest\.git") { break }
    if (Test-Path $dest) { Remove-Item -Recurse -Force $dest }
    Start-Sleep 15
  }
  if (Test-Path "$dest\.git") { $rev = (& git -C $dest rev-parse HEAD); L "OK repo $($r[1]) $rev" } else { L "FAIL repo $($r[1])"; $fail++ }
}
$dd = "$C\DNS-Challenge-DNSMOS"; New-Item -ItemType Directory -Force -Path $dd | Out-Null
foreach ($f in @("dnsmos_local.py","README.md","requirements.txt")) {
  & curl.exe -sS -L --retry 5 --retry-all-errors -o "$dd\$f" "https://raw.githubusercontent.com/microsoft/DNS-Challenge/master/DNSMOS/$f" 2>&1 | ForEach-Object { L "curl: $_" }
  L "code file $dd\$f $((Get-Item "$dd\$f").Length) bytes"
}
foreach ($it in $items) {
  $out = $it[1]
  if (-not (Test-Path $out)) { L "VERIFY MISSING $out"; $fail++; continue }
  $h = (Get-FileHash $out -Algorithm SHA256).Hash.ToLower()
  $len = (Get-Item $out).Length
  if ($h -eq $it[3] -and $len -eq $it[2]) { L "VERIFY OK $out $len SHA-256 OK" } else { L "VERIFY BAD $out $len $h"; $fail++ }
}
L "done; failures=$fail"
