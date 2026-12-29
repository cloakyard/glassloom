# Drive only the foreground search window on a disposable Windows desktop at 96 dpi.
param([Parameter(Mandatory=$true)][string]$Executable,
      [Parameter(Mandatory=$true)][string]$Plan,
      [Parameter(Mandatory=$true)][string]$OutputDirectory)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes,System.Windows.Forms,System.Drawing
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class SearchWindow {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h, ref long p);
    [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr dpi);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint flags, uint dx, uint dy, uint buttons, UIntPtr info);
}
'@
$null = [SearchWindow]::SetThreadDpiAwarenessContext([IntPtr](-4))
$null = New-Item -ItemType Directory -Path $OutputDirectory
$os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
function Confirm-Focus {
    if ([SearchWindow]::GetForegroundWindow() -ne $handle) {throw 'Search lost focus'}
}
function Move-Pointer([int]$X,[int]$Y) {
    Confirm-Focus
    if (![SearchWindow]::SetCursorPos(($left+$X),($top+$Y))) {throw 'Cursor failed'}
}
function Press-Button([uint32]$Flags) {
    [SearchWindow]::mouse_event($Flags,0,0,0,[UIntPtr]::Zero)
}
$env:GLASS_TRACE_FIXTURE = '1'
[ordered]@{os="Windows 11";build="$($os.CurrentBuild).$($os.UBR)";dpi=96;input='SendKeys, UI Automation and pointer'} |
    ConvertTo-Json | Set-Content -Encoding UTF8 (Join-Path $OutputDirectory 'host.json')

function Get-Peers {
    $root = [Windows.Automation.AutomationElement]::FromHandle($handle)
    $root.FindAll([Windows.Automation.TreeScope]::Descendants,[Windows.Automation.Condition]::TrueCondition)
}

function Read-Peers {
    foreach ($node in Get-Peers) {
        $item = $node.Current
        $role = $item.ControlType.ProgrammaticName -replace '^ControlType\.', ''
        if ($role -notin @('Edit','Text','Button','RadioButton','ListItem')) {continue}
        $box=$item.BoundingRectangle
        if ($box.IsEmpty) {continue}
        $record=[ordered]@{role=$role;name=$item.Name;focused=$item.HasKeyboardFocus;enabled=$item.IsEnabled;
            selected=$false;bounds=@(($box.X-$left),($box.Y-$top),$box.Width,$box.Height)}
        $pattern=$null
        if ($node.TryGetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern,[ref]$pattern)) {
            $record.selected=$pattern.Current.IsSelected
        }
        if ($role -eq 'Edit') {
            $record.value=$node.GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).Current.Value
        }
        $record
    }
}

function Click-Point([int]$X,[int]$Y) {
    Move-Pointer $X $Y
    Press-Button 2
    try {Start-Sleep -Milliseconds 44} finally {Press-Button 4}
}

$keys=@{down='{DOWN}';up='{UP}';escape='{ESC}';enter='{ENTER}';Tab='{TAB}';space=' ';backspace='{BACKSPACE}';
        'ctrl-Page_Down'='^{PGDN}';'ctrl-Page_Up'='^{PGUP}';F2='{F2}';F3='{F3}';F4='{F4}'}
foreach ($case in (Get-Content -Raw $Plan | ConvertFrom-Json)) {
    $mode = $case.mode
    $folder = Join-Path $OutputDirectory $mode
    $null = New-Item -ItemType Directory -Path $folder
    $launch = @{FilePath=$Executable;PassThru=$true;RedirectStandardOutput=(Join-Path $folder 'app.log');
                RedirectStandardError=(Join-Path $folder 'app.err')}
    if ($mode -eq 'water') {$launch.ArgumentList = '--water'}
    if ($case.text) {
        $labels = Join-Path $folder 'labels.json'
        [IO.File]::WriteAllText($labels,($case.text | ConvertTo-Json),[Text.UTF8Encoding]::new($false))
        $launch.ArgumentList = '--recovery "' + $labels + '" ' + $case.width
        if ($case.height -eq 142) {$launch.ArgumentList += ' --large'}
    }
    $app=Start-Process @launch
    $held = $false
    try {
        for ($i=0;$i -lt 80;$i++) {
            Start-Sleep -Milliseconds 150
            $app.Refresh()
            if ($app.HasExited) {throw 'Search exited early'}
            $handle = $app.MainWindowHandle
            if ($handle -ne [IntPtr]::Zero) {break}
        }
        if ($handle -eq [IntPtr]::Zero) {throw 'Missing search window'}
        $null = [SearchWindow]::SetForegroundWindow($handle)
        Start-Sleep -Milliseconds 600
        Confirm-Focus
        if ([SearchWindow]::GetDpiForWindow($handle) -ne 96) {throw 'Expected 96 DPI'}
        [long]$origin=0
        if (![SearchWindow]::ClientToScreen($handle,[ref]$origin)) {throw 'Missing client origin'}
        $left=[BitConverter]::ToInt32([BitConverter]::GetBytes($origin),0)
        $top=[BitConverter]::ToInt32([BitConverter]::GetBytes($origin),4)
        # A foreground HWND and the first UIA tree can precede the D3D frame.
        # Gate the first input on the client background.
        $probe = [Drawing.Bitmap]::new(1,1)
        $dc = [Drawing.Graphics]::FromImage($probe)
        try {
            for ($i=0;$i -lt 150;$i++) {
                Confirm-Focus
                $dc.CopyFromScreen(($left+8),($top+8),0,0,$probe.Size)
                $pixel = $probe.GetPixel(0,0)
                if ($pixel.R -gt 12 -or $pixel.G -gt 12 -or $pixel.B -gt 12) {break}
                Start-Sleep -Milliseconds 100
            }
            if ($i -eq 150) {throw "No rendered search in $mode"}
        } finally {
            $dc.Dispose()
            $probe.Dispose()
        }
        $states=[Collections.ArrayList]::new()
        foreach ($line in $case.steps) {
            Write-Output "$mode $line"
            $name,$action,$one,$two=$line -split ' '
            Confirm-Focus
            if ($action -in @('invoke','click')) {
                $label=if ($action -eq 'click' -or $one -eq 'action') {$case.text[2]} else {$one}
                $peer=Get-Peers | Where-Object {$_.Current.Name -eq $label} | Select-Object -First 1
                if (!$peer) {throw "Missing accessible $label"}
                if ($action -eq 'click') {
                    $box=$peer.Current.BoundingRectangle
                    Click-Point ($box.X-$left+$box.Width/2) ($box.Y-$top+$box.Height/2)
                } else {
                    $pattern=$null
                    if ($peer.TryGetCurrentPattern([Windows.Automation.InvokePattern]::Pattern,[ref]$pattern)) {
                        $pattern.Invoke()
                    } else {
                        $peer.GetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern).Select()
                    }
                }
            } elseif ($action -eq 'wheel') {
                Move-Pointer 150 80
                [SearchWindow]::mouse_event(2048,0,0,4294966096,[UIntPtr]::Zero)
            } elseif ($action -eq 'hold') {
                Move-Pointer $one $two
                Press-Button 2
                $held=$true
            } elseif ($action -eq 'release') {
                Press-Button 4
                $held=$false
            } elseif ($one) {
                Click-Point $action $one
            } elseif ($action) {
                $key=if ($keys.ContainsKey($action)) {$keys[$action]} else {$action}
                [Windows.Forms.SendKeys]::SendWait($key)
            }
            Start-Sleep -Milliseconds 300
            Confirm-Focus
            $peers=@(Read-Peers)
            $status=Get-Content (Join-Path $folder 'app.log') | Where-Object {$_ -match '^(search state |recovery calls )'} | Select-Object -Last 1
            if (!$status) {throw "Missing host state at $name"}
            $null=$states.Add([ordered]@{step=$name;status=[string]$status;peers=$peers})
            $states | ConvertTo-Json -Depth 5 | Set-Content -Encoding UTF8 (Join-Path $folder 'states.json')
            $bitmap = [Drawing.Bitmap]::new($case.width,$case.height)
            $graphics = [Drawing.Graphics]::FromImage($bitmap)
            try {
                $graphics.CopyFromScreen($left,$top,0,0,$bitmap.Size)
                $bitmap.Save((Join-Path $folder "$name.png"),[Drawing.Imaging.ImageFormat]::Png)
            } finally {
                $graphics.Dispose()
                $bitmap.Dispose()
            }
        }
    } finally {
        if ($held) {Press-Button 4}
        if (!$app.HasExited) { $null=$app.CloseMainWindow() }
        if (!$app.WaitForExit(3000)) { $app.Kill() }
        $app.Dispose()
    }
}
