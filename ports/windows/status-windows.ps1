# Interactive, English Windows 11 test desktop at 96 DPI. Use a fresh output directory.
param([Parameter(Mandatory=$true)][string]$Examples,
      [Parameter(Mandatory=$true)][string]$OutputDirectory,
      [switch]$Motion,
      [switch]$Reconnect)
$ErrorActionPreference = "Stop"
if ($Motion -and $Reconnect) {throw "Use separate directories for motion and reconnect runs"}
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes,System.Windows.Forms,WindowsBase
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class TrayInput {
    [StructLayout(LayoutKind.Sequential)]
    private struct Id { public uint Size; public IntPtr Owner; public uint Value; public Guid Guid; }
    [StructLayout(LayoutKind.Sequential)]
    private struct Rect { public int Left, Top, Right, Bottom; }
    [DllImport("shell32.dll")] private static extern int Shell_NotifyIconGetRect(ref Id id, out Rect bounds);
    private static bool Locate(IntPtr window, out Rect r) {
        // First registration in extra/windows.rs, scoped to this Lightbox HWND.
        Id id = new Id { Size = (uint)Marshal.SizeOf(typeof(Id)), Owner = window, Value = 0x474c0001 };
        return Shell_NotifyIconGetRect(ref id, out r) == 0;
    }
    public static bool Registered(IntPtr window) {
        Rect r;
        return Locate(window, out r);
    }
    public static bool OwnsPoint(IntPtr window, int x, int y) {
        Rect r;
        return Locate(window, out r) &&
            r.Left <= x && x < r.Right && r.Top <= y && y < r.Bottom;
    }
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr dpi);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint flags, uint dx, uint dy, uint data, UIntPtr info);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] public static extern IntPtr FindWindow(string cls, IntPtr title);
}
'@
$null = [TrayInput]::SetThreadDpiAwarenessContext([IntPtr](-4))
$dir = (New-Item -ItemType Directory -Path $OutputDirectory).FullName
$os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
function Find-Shell([string]$Class) {
    $window = [TrayInput]::FindWindow($Class,[IntPtr]::Zero)
    if ($window -eq [IntPtr]::Zero) {return}
    $node = [Windows.Automation.AutomationElement]::FromHandle($window)
    if ((Get-Process -Id $node.Current.ProcessId).ProcessName -ne 'explorer') {throw "Unexpected shell owner"}
    $node
}
function Named($root,[string]$name) {
    if (!$root) {return}
    $cond = New-Object Windows.Automation.PropertyCondition([Windows.Automation.AutomationElement]::NameProperty,$name)
    $root.FindAll([Windows.Automation.TreeScope]::Descendants,$cond) | Where-Object {
        !$_.Current.IsOffscreen -and !$_.Current.BoundingRectangle.IsEmpty
    }
}
function Click($node,[bool]$right=$false) {
    $box = $node.Current.BoundingRectangle
    $x = [int]($box.X+$box.Width/2)
    $y = [int]($box.Y+$box.Height/2)
    if (!$node.Current.IsEnabled -or ![TrayInput]::SetCursorPos($x,$y)) {throw 'Invalid tray target'}
    Start-Sleep -Milliseconds 200
    if ($node.Current.Name -cne 'Capture' -or $node.Current.IsOffscreen -or
        ![TrayInput]::OwnsPoint($handle, $x, $y)) {throw "Changed icon or wrong owner"}
    $down = if ($right) {8} else {2}
    [TrayInput]::mouse_event($down,0,0,0,[UIntPtr]::Zero)
    [TrayInput]::mouse_event(($down*2),0,0,0,[UIntPtr]::Zero)
    Start-Sleep -Milliseconds 300
    $null = [TrayInput]::SetCursorPos(($x-120),($y-70))
    Start-Sleep -Milliseconds 600
}
function Icon {
    $bar = Find-Shell 'Shell_TrayWnd'
    $icons = @(Named $bar 'Capture')
    if (!$icons.Count) {
        $open = Find-Shell 'TopLevelWindowForOverflowXamlIsland'
        if ($open -and $open.Current.ProcessId -eq $bar.Current.ProcessId) {
            $icons = @(Named $open 'Capture')
        }
    }
    if (!$icons.Count) {
        $arrow = @(Named $bar 'Show Hidden Icons')
        if ($arrow.Count -ne 1) {throw 'No unique overflow button'}
        $arrow[0].GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
        Start-Sleep -Milliseconds 750
        $menu = [Windows.Automation.AutomationElement]::FromHandle([TrayInput]::GetForegroundWindow())
        if ($menu.Current.ClassName -ne 'TopLevelWindowForOverflowXamlIsland' -or
            $menu.Current.ProcessId -ne $bar.Current.ProcessId) {throw 'Unexpected overflow owner'}
        $icons = @(Named $menu 'Capture')
    }
    # A hover tooltip can also be named Capture.
    $icons = @($icons | Where-Object { $_.Current.ClassName -eq 'SystemTray.NormalButton' })
    if ($icons.Count -ne 1) {throw "Expected one Capture button, found $($icons.Count)"}
    $icons[0]
}
function Owner {
    if ($app.HasExited -or [TrayInput]::GetForegroundWindow() -ne $handle) {throw 'Lightbox needs focus'}
    [Windows.Automation.AutomationElement]::FromHandle($handle)
}
function Send-Key($key) {
    $null = Owner
    [System.Windows.Forms.SendKeys]::SendWait($key)
    Start-Sleep -Milliseconds 400
}
function Snapshot([string]$step) {
    $root = Owner
    $states = [ordered]@{}
    foreach($label in 'Capture','Take Photo','Scan Document','Add Sketch','Next device','Done') {
        $nodes = @(Named $root $label)
        if ($nodes.Count -gt 1) {throw "Duplicate $label"}
        if ($nodes.Count) {
            $info = $nodes[0].Current
            $states[$label] = @($info.IsEnabled,$info.HasKeyboardFocus)
        }
    }
    $row = [ordered]@{step=$step;controls=$states}
    Write-Host ($row | ConvertTo-Json -Depth 6 -Compress)
    $row
}
$env:GLASS_LIGHTBOX_REPORT = Join-Path $dir 'actions.tsv'
$exe = Join-Path $Examples 'lightbox.exe'
$app = Start-Process -FilePath $exe -PassThru -RedirectStandardError (Join-Path $dir 'app.err')
try {
    for ($i=0;$i -lt 80;$i++) {
        Start-Sleep -Milliseconds 150
        $app.Refresh()
        $handle = $app.MainWindowHandle
        if ($handle -and (Test-Path $env:GLASS_LIGHTBOX_REPORT)) {break}
    }
    if (!$handle -or !(Select-String -Path $env:GLASS_LIGHTBOX_REPORT -Pattern '^registered\s')) {throw 'Missing registration'}
    $null = [TrayInput]::SetForegroundWindow($handle)
    Start-Sleep -Milliseconds 700
    $dpi = [TrayInput]::GetDpiForWindow($handle)
    if ($Reconnect) {
        . (Join-Path $PSScriptRoot 'status-reconnect.ps1')
        return
    }
    if ($Motion) {
        . (Join-Path $PSScriptRoot 'status-motion.ps1')
        return
    }
    $rows = @()
    $rows += Snapshot 'start'
    Click (Icon)
    $rows += Snapshot 'left'
    Send-Key '{DOWN}'
    $rows += Snapshot 'scan-focus'
    Send-Key '{ENTER}'
    $rows += Snapshot 'scan'
    Send-Key 'v'
    Click (Icon) $true
    $rows += Snapshot 'right'
    Send-Key ' '
    $rows += Snapshot 'device'
    Send-Key '{ESC}'
    $rows += Snapshot 'escape'
    Send-Key 'v'
    Click (Icon) $true
    $rows += Snapshot 'right-menu'
    Send-Key '{DOWN}{DOWN}'
    $rows += Snapshot 'sketch-focus'
    Send-Key '{ENTER}'
    $rows += Snapshot 'sketch'
    Send-Key 'd'
    Click (Icon)
    $rows += Snapshot 'offline'
    Send-Key '{DOWN}{ENTER}'
    $rows += Snapshot 'offline-return'
    Send-Key '{ESC}'
    $rows += Snapshot 'offline-escape'
    Click (Icon) $true
    $rows += Snapshot 'teardown'
    if (![TrayInput]::Registered($handle) -or !$app.CloseMainWindow() -or !$app.WaitForExit(6000)) {
        throw 'Could not close registered Lightbox window'
    }
    Start-Sleep -Milliseconds 500
    $removed = ![TrayInput]::Registered($handle)
    if (!$removed) {throw 'Tray icon still registered'}
    [ordered]@{build="$($os.CurrentBuild).$($os.UBR)";dpi=$dpi;steps=$rows;removed=$removed} |
        ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 (Join-Path $dir 'session.json')
} finally {
    if (!$app.HasExited) { $null = $app.CloseMainWindow(); if (!$app.WaitForExit(2000)) { $app.Kill() } }
}
