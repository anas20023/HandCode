Add-Type @'
using System;
using System.Runtime.InteropServices;
using System.Text;

public class WinCap {
    public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumWindowsProc cb, IntPtr lParam);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, StringBuilder s, int n);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT r);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int cmd);
    [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hWnd, IntPtr hdc, uint flags);
    [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr hWnd, IntPtr after, int x, int y, int cx, int cy, uint flags);

    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
}
'@

$title = if ($args.Count -gt 0) { $args[0] } else { 'HandCode' }
$outFile = if ($args.Count -gt 1) { $args[1] } else { 'D:\CSE\hc-screen.png' }

$handcodePids = (Get-Process HandCode -ErrorAction SilentlyContinue).Id
$target = [IntPtr]::Zero

$cb = [WinCap+EnumWindowsProc] {
    param($h, $p)
    $wpid = 0
    [WinCap]::GetWindowThreadProcessId($h, [ref]$wpid) | Out-Null
    if ($handcodePids -contains $wpid -and [WinCap]::IsWindowVisible($h)) {
        $sb = New-Object System.Text.StringBuilder 512
        [WinCap]::GetWindowText($h, $sb, 512) | Out-Null
        if ($sb.ToString() -like "*$title*") {
            $script:target = $h
        }
    }
    return $true
}
[WinCap]::EnumWindows($cb, [IntPtr]::Zero) | Out-Null

if ($target -eq [IntPtr]::Zero) {
    Write-Output "ERROR: no visible window titled '$title' found"
    exit 1
}

[WinCap]::ShowWindow($target, 9) | Out-Null   # SW_RESTORE
[WinCap]::BringWindowToTop($target) | Out-Null
[WinCap]::SetForegroundWindow($target) | Out-Null
Start-Sleep -Milliseconds 1500

$rect = New-Object WinCap+RECT
[WinCap]::GetWindowRect($target, [ref]$rect) | Out-Null
$w = $rect.Right - $rect.Left
$h = $rect.Bottom - $rect.Top
Write-Output "Capturing hwnd=$target size=${w}x${h}"

$bmp = New-Object System.Drawing.Bitmap $w, $h
$g = [System.Drawing.Graphics]::FromImage($bmp)
$hdc = $g.GetHdc()

# PrintWindow with PW_RENDERFULLCONTENT (2) asks the window to repaint itself
# into the DC, which works for GPU-composited windows that CopyFromScreen
# cannot capture.
$ok = [WinCap]::PrintWindow($target, $hdc, 2)
$g.ReleaseHdc($hdc)
$g.Dispose()

$bmp.Save($outFile, [System.Drawing.Imaging.ImageFormat]::Png)
$bmp.Dispose()
Write-Output "PrintWindow ok=$ok saved=$outFile"
