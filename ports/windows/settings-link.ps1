# Exercise the public library example on an isolated 96 DPI Windows desktop.
param([Parameter(Mandatory=$true)][string]$Executable,
      [Parameter(Mandatory=$true)][string]$OutputDirectory)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Text;
public static class LibraryWindow {
    public delegate bool Visitor(IntPtr hwnd, IntPtr unused);
    [DllImport("user32.dll")] static extern bool EnumWindows(Visitor visit, IntPtr unused);
    [DllImport("user32.dll")] static extern bool IsWindowVisible(IntPtr hwnd);
    [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr hwnd, out int pid);
    [DllImport("user32.dll", CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr hwnd, StringBuilder text, int length);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hwnd);
    [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr hwnd);
    [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr hwnd, [Out] int[] rect);
    [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr hwnd, ref long point);
    [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr dpi);
    public static IntPtr Find(int app, string title, int count) {
        int total = 0;
        IntPtr window = IntPtr.Zero;
        EnumWindows(delegate(IntPtr h, IntPtr unused) {
            int pid;
            GetWindowThreadProcessId(h, out pid);
            if (pid != app || !IsWindowVisible(h)) return true;
            var text = new StringBuilder(256);
            if (GetWindowText(h, text, text.Capacity) > 0) {
                total++;
                if (text.ToString() == title) window = h;
            }
            return true;
        }, IntPtr.Zero);
        return total == count ? window : IntPtr.Zero;
    }
}
'@
$null = [LibraryWindow]::SetThreadDpiAwarenessContext([IntPtr](-4))
$OutputDirectory = (New-Item -ItemType Directory -Path $OutputDirectory).FullName
$reader = Join-Path $PSScriptRoot 'read-controls.ps1'
$system = (Get-CimInstance Win32_OperatingSystem).Caption
$os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$states = [Collections.ArrayList]::new()
function Confirm-Owner([IntPtr]$Window) {
    if ($Window -eq [IntPtr]::Zero -or [LibraryWindow]::GetForegroundWindow() -ne $Window) {
        throw "Unexpected foreground window for $Window"
    }
}
function Send-Input([IntPtr]$Window, [string]$Keys) {
    Confirm-Owner $Window
    [System.Windows.Forms.SendKeys]::SendWait($Keys)
    Start-Sleep -Milliseconds 140
}
function Invoke-Link {
    Confirm-Owner $library
    & $reader -Window $library.ToInt64() -Operation invoke -Role Button -Name 'Open Settings'
}
function Read-State([string]$Step, [string]$Title, [int]$Count) {
    # Only initial activation and the deliberate switch back to the library
    # may be forced. A failed link or close must fail this foreground check.
    for ($i=0; $i -lt 100; $i++) {
        Start-Sleep -Milliseconds 120
        if ($app.HasExited) {throw "Library exited at $Step"}
        $handle = [LibraryWindow]::Find($app.Id, $Title, $Count)
        if ($handle -eq [IntPtr]::Zero) {continue}
        if ($Step -in @('initial','owner')) {
            $null = [LibraryWindow]::SetForegroundWindow($handle)
        }
        if ([LibraryWindow]::GetForegroundWindow() -eq $handle) {break}
    }
    if ($i -eq 100) {throw "Missing active $Title at $Step"}
    Start-Sleep -Milliseconds 650
    Confirm-Owner $handle
    [long]$origin=0
    $rect = [int[]]::new(4)
    if (![LibraryWindow]::GetClientRect($handle,$rect) -or ![LibraryWindow]::ClientToScreen($handle,[ref]$origin)) {
        throw "No visible client at $Step"
    }
    $left = [BitConverter]::ToInt32([BitConverter]::GetBytes($origin),0)
    $top = [BitConverter]::ToInt32([BitConverter]::GetBytes($origin),4)
    $ui = & $reader -Window $handle.ToInt64() -ClientX $left -ClientY $top | ConvertFrom-Json
    $bitmap = [Drawing.Bitmap]::new($rect[2], $rect[3])
    $dc = [Drawing.Graphics]::FromImage($bitmap)
    try {
        Confirm-Owner $handle
        $dc.CopyFromScreen($left,$top,0,0,$bitmap.Size)
        $bitmap.Save((Join-Path $OutputDirectory "$Step.png"),[Drawing.Imaging.ImageFormat]::Png)
    } finally {
        $dc.Dispose()
        $bitmap.Dispose()
    }
    $null = $states.Add([ordered]@{state=$Step; title=$Title; window=$handle.ToInt64(); windows=$Count
        size=@($rect[2],$rect[3]); dpi=[LibraryWindow]::GetDpiForWindow($handle); automation=$ui})
    [ordered]@{os=$system;build="$($os.CurrentBuild).$($os.UBR)";input="UI Automation, SendKeys";states=$states} |
        ConvertTo-Json -Depth 12 | Set-Content -Encoding UTF8 (Join-Path $OutputDirectory 'observations.json')
    return $handle
}
$app=Start-Process -FilePath $Executable -PassThru -NoNewWindow
try {
    $library = Read-State initial 'Place Library' 1
    Send-Input $library '^f'
    Send-Input $library 'p'
    $null = Read-State filtered 'Place Library' 1
    Invoke-Link
    $panel = Read-State linked 'Library Settings' 2
    Send-Input $panel '^a'
    Send-Input $panel 'atlas'
    $null = Read-State edited 'Library Settings' 2
    $null = Read-State owner 'Place Library' 2
    Invoke-Link
    $null = Read-State reused 'Library Settings' 2
    Send-Input $panel '^w'
    $null = Read-State returned 'Place Library' 1
    Send-Input $library 'z'
    $null = Read-State guard 'Place Library' 1
    Invoke-Link
    $reopened = Read-State reopened 'Library Settings' 2
    Send-Input $reopened '^w'
    $null = Read-State closed 'Place Library' 1
} finally {
    if (!$app.HasExited) {$app.Kill()}
}
