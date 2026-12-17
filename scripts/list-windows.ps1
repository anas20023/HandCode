Add-Type @'
using System;
using System.Runtime.InteropServices;
using System.Text;

public class WinEnum {
    public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);
    [DllImport("user32.dll")] public static extern bool EnumWindows(EnumWindowsProc cb, IntPtr lParam);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, StringBuilder s, int n);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT r);
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
}
'@

$handcodePids = (Get-Process HandCode -ErrorAction SilentlyContinue).Id
Write-Output ("HandCode pids: " + ($handcodePids -join ','))

$found = New-Object System.Collections.ArrayList
$cb = [WinEnum+EnumWindowsProc] {
    param($h, $p)
    $wpid = 0
    [WinEnum]::GetWindowThreadProcessId($h, [ref]$wpid) | Out-Null
    if ($handcodePids -contains $wpid) {
        $sb = New-Object System.Text.StringBuilder 512
        [WinEnum]::GetWindowText($h, $sb, 512) | Out-Null
        $rect = New-Object WinEnum+RECT
        [WinEnum]::GetWindowRect($h, [ref]$rect) | Out-Null
        $null = $found.Add(("hwnd={0} visible={1} pid={2} rect={3},{4},{5}x{6} title=[{7}]" -f `
            $h, [WinEnum]::IsWindowVisible($h), $wpid, $rect.Left, $rect.Top, `
            ($rect.Right - $rect.Left), ($rect.Bottom - $rect.Top), $sb.ToString()))
    }
    return $true
}
[WinEnum]::EnumWindows($cb, [IntPtr]::Zero) | Out-Null

Write-Output "--- windows ---"
$found | ForEach-Object { Write-Output $_ }
