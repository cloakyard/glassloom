# Drive only the foreground table window on a disposable Windows desktop at 96 dpi.
param([Parameter(Mandatory=$true)][string]$Executable,
      [Parameter(Mandatory=$true)][string]$Steps,
      [Parameter(Mandatory=$true)][string]$OutputDirectory)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes,System.Windows.Forms,System.Drawing
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class TableWindow {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h, ref long p);
    [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr dpi);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint flags, uint dx, uint dy, uint buttons, UIntPtr info);
}
'@
$null = [TableWindow]::SetThreadDpiAwarenessContext([IntPtr](-4))
$null = New-Item -ItemType Directory -Path $OutputDirectory
$os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
function Confirm-Focus {
    if ([TableWindow]::GetForegroundWindow() -ne $handle) {throw 'Table lost focus'}
}
function Move-Pointer([int]$X,[int]$Y) {
    Confirm-Focus
    if (![TableWindow]::SetCursorPos(($left+$X),($top+$Y))) {throw 'Cursor failed'}
}
function Press-Button([uint32]$Flags) {
    [TableWindow]::mouse_event($Flags,0,0,0,[UIntPtr]::Zero)
}
function Get-TableState([string]$Name) {
    Confirm-Focus
    $root = [Windows.Automation.AutomationElement]::FromHandle($handle)
    $condition = [Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::NameProperty,'Releases')
    $table = $root.FindFirst([Windows.Automation.TreeScope]::Descendants,$condition)
    if (!$table) {throw "Missing table in $Name"}
    $nodes = $table.FindAll([Windows.Automation.TreeScope]::Children,[Windows.Automation.Condition]::TrueCondition)
    $rows = foreach ($node in $nodes) {
        $item = $node.Current
        $box = $item.BoundingRectangle
        if (!$box.IsEmpty) {
            [ordered]@{label=$item.Name;top=($box.Y-$top);height=$box.Height;width=$box.Width}
        }
    }
    [ordered]@{step=$Name;focused=[Windows.Automation.AutomationElement]::FocusedElement.Current.Name;rows=@($rows)}
}
$keys = @{left='{LEFT}';right='{RIGHT}';up='{UP}';down='{DOWN}';home='{HOME}';f6='{F6}';
    'alt-left'='%{LEFT}';'alt-home'='%{HOME}';enter='{ENTER}';escape='{ESC}';'shift-down'='+{DOWN}';'shift-up'='+{UP}'}
$stepsList = Get-Content $Steps
foreach ($mode in 'core','columns','single','pair','reversed','escape') {
    $folder = Join-Path $OutputDirectory $mode
    $null = New-Item -ItemType Directory -Path $folder
    $launch = if ($mode -in @('core','columns')) { '--study' } else { '--study --manual-pair' }
    $app = Start-Process -FilePath $Executable -ArgumentList $launch -PassThru -RedirectStandardOutput (Join-Path $folder 'app.log') -RedirectStandardError (Join-Path $folder 'app.err')
    $held = $false
    try {
        for ($i=0;$i -lt 80;$i++) {
            Start-Sleep -Milliseconds 150
            $app.Refresh()
            if ($app.HasExited) {throw 'Table exited early'}
            $handle = $app.MainWindowHandle
            if ($handle -ne [IntPtr]::Zero) {break}
        }
        if ($handle -eq [IntPtr]::Zero) {throw 'Missing table window'}
        $null = [TableWindow]::SetForegroundWindow($handle)
        Start-Sleep -Milliseconds 600
        Confirm-Focus
        if ([TableWindow]::GetDpiForWindow($handle) -ne 96) {throw 'Expected 96 DPI'}
        [long]$origin=0
        if (![TableWindow]::ClientToScreen($handle,[ref]$origin)) {throw 'Missing client origin'}
        $left=[BitConverter]::ToInt32([BitConverter]::GetBytes($origin),0)
        $top=[BitConverter]::ToInt32([BitConverter]::GetBytes($origin),4)
        # A foreground HWND and the first UIA tree can precede the D3D frame.
        # Gate the first input on the same background sample as table.py.
        $probe = [Drawing.Bitmap]::new(1,1)
        $dc = [Drawing.Graphics]::FromImage($probe)
        try {
            for ($i=0;$i -lt 150;$i++) {
                Confirm-Focus
                $dc.CopyFromScreen(($left+8),($top+8),0,0,$probe.Size)
                $pixel = $probe.GetPixel(0,0)
                if ($pixel.R -eq 56 -and $pixel.G -eq 143 -and $pixel.B -eq 163) {break}
                Start-Sleep -Milliseconds 100
            }
            if ($i -eq 150) {throw "No rendered table in $mode"}
        } finally {
            $dc.Dispose()
            $probe.Dispose()
        }
        $states = foreach ($line in $stepsList) {
            $group,$name,$params = $line -split ':'
            if ($group -ne $mode) {continue}
            Confirm-Focus
            $parts=@($params)
            if ($null -eq $params) {
                if ($name -ne 'initial') {throw "Missing action in $line"}
            } elseif ($parts.Count -eq 1) {
                [Windows.Forms.SendKeys]::SendWait($keys[$parts[0]])
            } elseif ($parts[0] -eq 'cancel-release') {
                [Windows.Forms.SendKeys]::SendWait('{ESC}')
                Press-Button 4
                $held=$false
            } else {
                $hold=($parts[0] -eq 'hold')
                if ($hold) {$parts=$parts[1..4]}
                Move-Pointer $parts[0] $parts[1]
                Press-Button 2
                $held=$true
                Start-Sleep -Milliseconds 25
                if ($parts.Count -eq 4) {
                    Move-Pointer $parts[2] $parts[3]
                    Start-Sleep -Milliseconds 10
                }
                if (!$hold) {Press-Button 4; $held=$false}
            }
            Start-Sleep -Milliseconds 220
            Confirm-Focus
            $bitmap = [Drawing.Bitmap]::new(560,328)
            $graphics = [Drawing.Graphics]::FromImage($bitmap)
            try {
                $graphics.CopyFromScreen($left,$top,0,0,$bitmap.Size)
                $bitmap.Save((Join-Path $folder "$name.png"),[Drawing.Imaging.ImageFormat]::Png)
            } finally {
                $graphics.Dispose()
                $bitmap.Dispose()
            }
            Get-TableState $name
        }
        $states | ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 (Join-Path $folder 'states.json')
    } finally {
        if ($held) {Press-Button 4}
        if (!$app.HasExited) { $null=$app.CloseMainWindow() }
        if (!$app.WaitForExit(3000)) { $app.Kill() }
        $app.Dispose()
    }
}
