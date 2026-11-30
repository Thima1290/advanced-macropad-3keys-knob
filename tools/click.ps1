# Clica numa posição relativa à janela do MacroPad (para testes visuais)
param([int]$X, [int]$Y)
Add-Type @'
using System; using System.Runtime.InteropServices;
public class WC { [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
[DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
[DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
[DllImport("user32.dll")] public static extern void mouse_event(uint f, uint x, uint y, uint d, UIntPtr e);
public struct RECT { public int L,T,R,B; } }
'@
$pr = Get-Process python, pythonw -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowTitle -eq 'MacroPad' } | Select-Object -First 1
$h = $pr.MainWindowHandle
[WC]::SetForegroundWindow($h) | Out-Null
$r = New-Object WC+RECT; [WC]::GetWindowRect($h, [ref]$r) | Out-Null
[WC]::SetCursorPos($r.L + $X, $r.T + $Y) | Out-Null
Start-Sleep -Milliseconds 120
[WC]::mouse_event(2, 0, 0, 0, [UIntPtr]::Zero); [WC]::mouse_event(4, 0, 0, 0, [UIntPtr]::Zero)
Start-Sleep -Milliseconds 500
