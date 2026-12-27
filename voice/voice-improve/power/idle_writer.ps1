$sig = @'
using System; using System.Runtime.InteropServices;
public static class VIIdle {
  [StructLayout(LayoutKind.Sequential)] struct LII { public uint cbSize; public uint dwTime; }
  [DllImport("user32.dll")] static extern bool GetLastInputInfo(ref LII p);
  public static double Seconds() { LII l = new LII(); l.cbSize = (uint)Marshal.SizeOf(l);
    if (!GetLastInputInfo(ref l)) return -1; return ((uint)Environment.TickCount - l.dwTime) / 1000.0; }
}
'@
Add-Type -TypeDefinition $sig
$f = 'C:\cluster\voice-improve\state\console_idle.json'
New-Item -ItemType Directory -Force (Split-Path $f) | Out-Null
while ($true) {
  $o = @{ ts = (Get-Date).ToString('o'); idle_s = [math]::Round([VIIdle]::Seconds(), 0) } | ConvertTo-Json -Compress
  [IO.File]::WriteAllText("$f.tmp", $o); Move-Item -Force "$f.tmp" $f
  Start-Sleep -Seconds 60
}
