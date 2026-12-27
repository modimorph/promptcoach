'--- venv log'; if(Test-Path C:\cluster\asr-venv.log){Get-Content C:\cluster\asr-venv.log -Encoding Unicode | Select -Last 8}
'--- dl log'; Get-Content C:\cluster\asr-download.log -Encoding UTF8 | Select -Last 6
$s=(Get-ChildItem C:\models\asr -Recurse -File | Measure-Object Length -Sum).Sum; "bytes=$s"
'--- tasks'; schtasks /query /tn cluster-asr-run /fo list | Select-String Status; schtasks /query /tn cluster-asr-download /fo list | Select-String Status
(Get-NetAdapterStatistics -Name 'Wi-Fi').ReceivedBytes
