# Replay intrinsic_grid, stack_reader or the adaptive editor example in a disposable Windows desktop.
param([Parameter(Mandatory=$true)][string]$Executable,
      [Parameter(Mandatory=$true,ParameterSetName='Grid')][string]$Points,
      [Parameter(ParameterSetName='Grid')][switch]$Reader,
      [Parameter(Mandatory=$true,ParameterSetName='Adaptive')][switch]$Adaptive,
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
$offsetX, $offsetY, $width, $height = 40, 34, 440, 312
$advance = ' '
if ($Adaptive) {
    $advance = 'c'
    $poses = foreach ($name in 'roomy','exact','narrow','short','compact','below','fallback','restored') {
        @{name=$name;points=@(@(292,66),@(152,156),@(432,156),@(396,66))}
    }
} else {
    $poses = Get-Content -Raw $Points | ConvertFrom-Json
    if ($Reader) {
        if ($poses.Count -ne 72) {throw 'Expected 72 reader poses'}
        $height = 408
    } elseif ($poses.Count -ne 36) {throw 'Expected 36 poses'}
}
function Confirm-GridFocus {
    if ([GridWindow]::GetForegroundWindow() -ne $handle) {throw 'Grid window lost focus'}
}
function Send-GridKey([string]$Keys) {
    Confirm-GridFocus
    [Windows.Forms.SendKeys]::SendWait($Keys)
}
function Get-GridEditors {
    $root = [Windows.Automation.AutomationElement]::FromHandle($handle)
    $names = if ($Reader) { @('Name','City') } else { @('Enter name','Enter city') }
    $root.FindAll([Windows.Automation.TreeScope]::Descendants,
        [Windows.Automation.Condition]::TrueCondition) | Where-Object {
            $_.Current.Name -in $names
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
$modes = if ($Reader) { 'vertical-stack','horizontal-stack','vertical-grid','horizontal-grid','tiles' } else { 'fields','tiles' }
foreach ($mode in $modes) {
    $folder = $OutputDirectory
    if ($Reader -and $mode -ne 'tiles') {
        $folder = Join-Path $OutputDirectory $mode
        $null = New-Item -ItemType Directory -Path $folder
    }
    $options = @{FilePath=$Executable;PassThru=$true;RedirectStandardOutput=(Join-Path $OutputDirectory "$mode.log");
                 RedirectStandardError=(Join-Path $OutputDirectory "$mode.err")}
    if ($mode -ne 'tiles') {
        $options.ArgumentList = if ($Reader) { "--focus-study $mode" } else { '--focus-study' }
    }
    if ($Adaptive -and $mode -eq 'tiles') {
        $options.ArgumentList = '--study'
        $offsetX, $offsetY, $width, $height = 0, 0, 584, 364
    }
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
        $left = [BitConverter]::ToInt32([BitConverter]::GetBytes($origin),0) + $offsetX*$scale
        $top = [BitConverter]::ToInt32([BitConverter]::GetBytes($origin),4) + $offsetY*$scale
        if ($mode -ne 'tiles') {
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
            $record | ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 (Join-Path $folder 'fields.json')
        } else {
            for ($i=0; $i -lt $poses.Count; $i++) {
                if ($i) {Send-GridKey $advance}
                if ($Reader -and $poses[$i].kind -eq 'interrupt') {
                    Start-Sleep -Milliseconds 85
                    Send-GridKey '{F3}'
                }
                if ($Reader -and $poses[$i].name -like '*-animated') {Start-Sleep -Milliseconds 550}
                Start-Sleep -Milliseconds 180
                Confirm-GridFocus
                $bitmap = [Drawing.Bitmap]::new([int]($width*$scale),[int]($height*$scale))
                $graphics = [Drawing.Graphics]::FromImage($bitmap)
                try {
                    $graphics.CopyFromScreen($left,$top,0,0,$bitmap.Size)
                    $stem = if ($Adaptive) { $poses[$i].name } else { $i }
                    $bitmap.Save((Join-Path $OutputDirectory "$stem.png"),[Drawing.Imaging.ImageFormat]::Png)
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
            if ($Reader) {
                Send-GridKey $advance
                Start-Sleep -Milliseconds 200
            }
        }
    } finally {
        if (!$app.HasExited) { $null = $app.CloseMainWindow() }
        if (!$app.WaitForExit(3000)) { $app.Kill() }
        $app.Dispose()
    }
}
if ($Adaptive) {
    Get-Content (Join-Path $OutputDirectory 'tiles.log') | Where-Object { $_ -like 'adaptive hit *' } |
        ForEach-Object { $_ -replace '^adaptive hit ','' } | Set-Content -Encoding Ascii (Join-Path $OutputDirectory 'hits.txt')
}
