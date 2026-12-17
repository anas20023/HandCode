param(
    [string]$UserDataDir = "D:\CSE\hc-app-data",
    [string]$ExtensionsDir = "D:\CSE\hc-app-data\extensions",
    [string]$Folder = "D:\CSE\hc-test",
    [int]$Port = 9342,
    [switch]$Trace,
    [switch]$Gpu,
    [string]$Exe = "D:\CSE\handcode-win32-x64\HandCode.exe"
)

$arguments = @(
    "--user-data-dir=$UserDataDir",
    "--extensions-dir=$ExtensionsDir",
    "--remote-debugging-port=$Port"
)
if ($Trace) { $arguments += "--log" ; $arguments += "trace" }
if (-not $Gpu) { $arguments += "--disable-gpu" }
$arguments += "--no-sandbox"
$arguments += $Folder

Start-Process -FilePath $Exe -ArgumentList $arguments -WorkingDirectory (Split-Path $Exe)
Write-Output "launched: $Exe $($arguments -join ' ')"
