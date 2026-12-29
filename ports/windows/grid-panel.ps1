# Replay only the intrinsic_grid example in a disposable Windows desktop.
param([Parameter(Mandatory=$true)][string]$Executable,
      [Parameter(Mandatory=$true)][string]$Points,
      [Parameter(Mandatory=$true)][string]$OutputDirectory)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes,System.Windows.Forms,System.Drawing
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class GridWindow {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h, ref long p);
    [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr dpi);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint flags, uint dx, uint dy, uint buttons, UIntPtr info);
}
'@
$null = [GridWindow]::SetThreadDpiAwarenessContext([IntPtr](-4))
$null = New-Item -ItemType Directory -Path $OutputDirectory
$os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$poses = Get-Content -Raw $Points | ConvertFrom-Json
if ($poses.Count -ne 36) {throw 'Expected 36 poses'}
function Confirm-GridFocus {
    if ([GridWindow]::GetForegroundWindow() -ne $handle) {throw 'Grid window lost focus'}
}
function Send-GridKey([string]$Keys) {
    Confirm-GridFocus
    [Windows.Forms.SendKeys]::SendWait($Keys)
}
function Get-GridEditors {
    $root = [Windows.Automation.AutomationElement]::FromHandle($handle)
    $root.FindAll([Windows.Automation.TreeScope]::Descendants,
        [Windows.Automation.Condition]::TrueCondition) | Where-Object {
            $_.Current.Name -in @('Enter name','Enter city')
        }
}
function Save-GridState([string]$Step) {
    Start-Sleep -Milliseconds 230
    Confirm-GridFocus
    $controls = @(foreach ($child in Get-GridEditors) {
        $item = $child.Current
        $box = $item.BoundingRectangle
        $value = $child.GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).Current.Value
        [ordered]@{name=$item.Name;role=$item.ControlType.ProgrammaticName;value=[string]$value;
            focused=$item.HasKeyboardFocus;enabled=$item.IsEnabled;
            bounds=@((($box.X-$left)/$scale),(($box.Y-$top)/$scale),($box.Width/$scale),($box.Height/$scale))}
    })
    if ($controls.Count -ne 2) {throw "Missing editors in $Step"}
    $null = $states.Add([ordered]@{step=$Step;controls=$controls})
}
foreach ($mode in 'fields','tiles') {
    $options = @{FilePath=$Executable;PassThru=$true;RedirectStandardOutput=(Join-Path $OutputDirectory "$mode.log");
                 RedirectStandardError=(Join-Path $OutputDirectory "$mode.err")}
    if ($mode -eq 'fields') { $options.ArgumentList = '--focus-study' }
    $app = Start-Process @options
    try {
        for ($i=0; $i -lt 80; $i++) {
            Start-Sleep -Milliseconds 150
            $app.Refresh()
            if ($app.HasExited) {throw "Grid exited with $($app.ExitCode)"}
            $handle = $app.MainWindowHandle
            if ($handle -ne [IntPtr]::Zero) { break }
        }
        if ($handle -eq [IntPtr]::Zero) {throw 'Missing grid window'}
        $null = [GridWindow]::SetForegroundWindow($handle)
        Start-Sleep -Milliseconds 600
        Confirm-GridFocus
        $dpi = [GridWindow]::GetDpiForWindow($handle)
        $scale = $dpi/96.0
        [long]$origin = 0
        if (![GridWindow]::ClientToScreen($handle,[ref]$origin)) {throw 'Missing client origin'}
        $left = [BitConverter]::ToInt32([BitConverter]::GetBytes($origin),0) + 40*$scale
        $top = [BitConverter]::ToInt32([BitConverter]::GetBytes($origin),4) + 34*$scale
        if ($mode -eq 'fields') {
            $states = [System.Collections.ArrayList]::new()
            for ($i=0;$i -lt 40;$i++) {
                if (@(Get-GridEditors).Count -eq 2) {break}
                Start-Sleep -Milliseconds 150
            }
            Save-GridState 'initial'
            @(Get-GridEditors)[0].SetFocus()
            Save-GridState 'focus-first'
            foreach ($step in ([ordered]@{touch='{F2}';'type-first'='a';tab='{TAB}';desktop='{F2}';'type-second'='b';backtab='+{TAB}'}).GetEnumerator()) {
                Send-GridKey $step.Value
                Save-GridState $step.Key
            }
            $record = [ordered]@{build="$($os.CurrentBuild).$($os.UBR)";dpi=$dpi;states=$states}
            $record | ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 (Join-Path $OutputDirectory 'fields.json')
        } else {
            for ($i=0; $i -lt $poses.Count; $i++) {
                if ($i) {Send-GridKey ' '}
                Start-Sleep -Milliseconds 180
                Confirm-GridFocus
                $bitmap = [Drawing.Bitmap]::new([int](440*$scale),[int](312*$scale))
                $graphics = [Drawing.Graphics]::FromImage($bitmap)
                try {
                    $graphics.CopyFromScreen($left,$top,0,0,$bitmap.Size)
                    $bitmap.Save((Join-Path $OutputDirectory "$i.png"),[Drawing.Imaging.ImageFormat]::Png)
                } finally {
                    $graphics.Dispose()
                    $bitmap.Dispose()
                }
                foreach ($p in $poses[$i].points) {
                    Confirm-GridFocus
                    if (![GridWindow]::SetCursorPos(($left+$p[0]*$scale),($top+$p[1]*$scale))) {throw 'Cursor failed'}
                    [GridWindow]::mouse_event(2,0,0,0,[UIntPtr]::Zero)
                    [GridWindow]::mouse_event(4,0,0,0,[UIntPtr]::Zero)
                    Start-Sleep -Milliseconds 25
                }
            }
        }
    } finally {
        if (!$app.HasExited) { $null = $app.CloseMainWindow() }
        if (!$app.WaitForExit(3000)) { $app.Kill() }
        $app.Dispose()
    }
}
