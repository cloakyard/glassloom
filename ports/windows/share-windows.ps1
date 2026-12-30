# Interactive, English Windows 11 test desktop only. Never invoke a share target.
# The single Copy link case requires an empty or plain-text clipboard.
param([Parameter(Mandatory=$true)][string]$Executable,
      [Parameter(Mandatory=$true)][string]$OutputDirectory)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes,System.Windows.Forms
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class ShareWindow {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr dpi);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr info);
    [DllImport("user32.dll")] public static extern void mouse_event(uint flags, uint dx, uint dy, uint buttons, UIntPtr info);
}
'@
$null = [ShareWindow]::SetThreadDpiAwarenessContext([IntPtr](-4))
$dir = (New-Item -ItemType Directory -Path $OutputDirectory).FullName
$os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
function Outcomes {
    Get-Content $log | Where-Object { $_ -like 'postcard *' } | ForEach-Object { $_.ToString() }
}
function Foreground { [ShareWindow]::GetForegroundWindow() }
function Assert-Focus([IntPtr]$Window) {
    if (!$Window -or (Foreground) -ne $Window) {throw 'Unexpected foreground window'}
}
function Send-Input([IntPtr]$Window,[string]$Keys) {
    Assert-Focus $Window
    [System.Windows.Forms.SendKeys]::SendWait($Keys)
    Start-Sleep -Milliseconds 200
}
function Nodes([IntPtr]$Window) {
    $root = [Windows.Automation.AutomationElement]::FromHandle($Window)
    $root.FindAll([Windows.Automation.TreeScope]::Descendants,[Windows.Automation.Condition]::TrueCondition)
}
function Find-Button([string]$Name) {
    $buttons = @(Nodes $handle | Where-Object { $_.Current.ControlType -eq [Windows.Automation.ControlType]::Button -and $_.Current.Name -ceq $Name })
    if ($buttons.Count -ne 1 -or !$buttons[0].Current.IsEnabled) {throw "Expected one enabled $Name button"}
    $buttons[0]
}
function Click-Button([string]$Name) {
    Assert-Focus $handle
    $box = (Find-Button $Name).Current.BoundingRectangle
    if ($box.IsEmpty -or ![ShareWindow]::SetCursorPos(($box.X+$box.Width/2),($box.Y+$box.Height/2))) {throw 'Pointer failed'}
    Start-Sleep -Milliseconds 120
    Assert-Focus $handle
    [ShareWindow]::mouse_event(2,0,0,0,[UIntPtr]::Zero)
    [ShareWindow]::mouse_event(4,0,0,0,[UIntPtr]::Zero)
    Start-Sleep -Milliseconds 250
}
$env:GLASS_POSTCARD_REPORT=$null
$env:GLASS_POSTCARD_TRACE='1'
$log = Join-Path $dir 'app.log'
$app=Start-Process -FilePath $Executable -PassThru -RedirectStandardOutput $log -RedirectStandardError (Join-Path $dir 'app.err')
try {
    for ($i=0;$i -lt 80;$i++) {
        Start-Sleep -Milliseconds 150
        $app.Refresh()
        if ($app.HasExited) {throw 'Example exited early'}
        $handle = $app.MainWindowHandle
        if ($handle -ne [IntPtr]::Zero) {break}
    }
    if (!$handle) {throw 'Missing Postcard window'}
    $null = [ShareWindow]::SetForegroundWindow($handle)
    Start-Sleep -Milliseconds 800
    Assert-Focus $handle
    $dpi = [ShareWindow]::GetDpiForWindow($handle)
    $cases = @()
    $url='https://example.org/trails?bay=west&stop=jetty#sunset'
    foreach ($mode in 'l','t','copy','t','escape-link','escape-text') {
        $index = if ($mode -in @('t','escape-text')) {2} else {3}
        $inputKey = if ($index -eq 2) {'t'} else {'l'}
        Send-Input $handle $inputKey
        $before = (Find-Button 'Share').Current
        if (!$before.HasKeyboardFocus) {throw 'Opener lost focus before Space'}
        Send-Input $handle ' '
        Start-Sleep -Milliseconds 400
        Click-Button ('Share'+[char]0x2026)
        Start-Sleep -Seconds 3
        for($i=0;$i -lt 100;$i++){
            $shell = Foreground
            if ($shell -ne [IntPtr]::Zero -and $shell -ne $handle) {
                $root = [Windows.Automation.AutomationElement]::FromHandle($shell)
                if ($root.Current.ClassName -eq 'ApplicationFrameWindow' -and
                    (Get-Process -Id $root.Current.ProcessId).ProcessName -eq 'explorer') {
                    $peers = @(Nodes $shell)
                    $close = @($peers | Where-Object { $_.Current.AutomationId -ceq 'SharePickerCloseButton' })
                    $links = @($peers | Where-Object { $_.Current.AutomationId -ceq 'LinkPreviewUrl' })
                    if ($close.Count -eq 1 -and ($index -eq 2 -or $links.Count -eq 1)) {break}
                }
            }
            Start-Sleep -Milliseconds 140
        }
        if ($i -eq 100) {throw 'No foreground Windows share flyout'}
        Assert-Focus $shell
        $closeId = $close[0].Current.AutomationId
        $link = if ($links.Count) {$links[0].Current.Name} else {$null}
        if (($index -eq 3 -and $link -cne $url) -or ($index -eq 2 -and $link)) {throw 'Unexpected reviewed URL'}
        $closeNode = $close[0].Current
        if ($closeNode.ControlType -ne [Windows.Automation.ControlType]::Button -or
            $closeNode.Name -cne 'Close' -or !$closeNode.IsEnabled) {throw 'Wrong system Close button'}
        $box = $closeNode.BoundingRectangle
        if ($box.IsEmpty -or $box.Width -le 0 -or $box.Height -le 0) {throw 'Hidden Close button'}
        $count = @(Outcomes).Count
        if ($count -ne $cases.Count) {throw 'Early or extra completion'}
        $copied = $null
        if ($mode -eq 'copy') {
            $button = @($peers | Where-Object { $_.Current.AutomationId -ceq 'CopyLinkButton' -and $_.Current.Name -ceq 'Copy link' })
            if ($button.Count -ne 1) {throw 'No unique Copy link button'}
            $saved = [System.Windows.Forms.Clipboard]::GetDataObject()
            if ($saved -and ($saved.GetFormats($false) | Where-Object { $_ -notin @('Text','UnicodeText','Locale','OEMText','System.String') })) {throw 'Clipboard busy'}
            $prior = [System.Windows.Forms.Clipboard]::GetText()
            if ($prior -ceq $url) {throw 'Clipboard already contains the URL'}
            Assert-Focus $shell
            $button[0].GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
            for ($i=0;$i -lt 40;$i++) {
                Start-Sleep -Milliseconds 100
                if ([System.Windows.Forms.Clipboard]::GetText() -ceq $url) {break}
            }
            if ($i -eq 40) {throw 'Expected the exact URL on the clipboard'}
            $copied = $url
            if ($prior) {[System.Windows.Forms.Clipboard]::SetText($prior)} else {[System.Windows.Forms.Clipboard]::Clear()}
        }
        Assert-Focus $shell
        if (@(Outcomes).Count -ne $count) {throw 'A local copy must not complete sharing'}
        $escape = $mode -like 'escape-*'
        $held = 0
        if ($escape) {
            # Probe the system dialog itself. This Windows build keeps it
            # open, so record each observation and use only its Close button.
            $close[0].SetFocus()
            Start-Sleep -Milliseconds 350
            Assert-Focus $shell
            if (!$close[0].Current.HasKeyboardFocus) {throw 'Missing keyboard focus on Close'}
            for ($press=0;$press -lt 2;$press++) {
                Assert-Focus $shell
                try {
                    [ShareWindow]::keybd_event(27,1,0,[UIntPtr]::Zero)
                    Start-Sleep -Milliseconds 80
                } finally {
                    [ShareWindow]::keybd_event(27,1,2,[UIntPtr]::Zero)
                }
                Start-Sleep -Milliseconds 1200
                if ((Foreground) -ne $shell) {break}
                if (@(Outcomes).Count -ne $count -or !$close[0].Current.IsEnabled) {
                    throw 'Unexpected completion or missing Close while probing Escape'
                }
                $held++
            }
        }
        $dismissal = 'Escape'
        if (!$escape -or $held -eq 2) {
            Assert-Focus $shell
            $close[0].GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
            $dismissal = 'Close'
        }
        for ($i=0;$i -lt 60;$i++) {
            Start-Sleep -Milliseconds 100
            if ((Foreground) -eq $handle -and @(Outcomes).Count -gt $count) {break}
        }
        Assert-Focus $handle
        Start-Sleep -Milliseconds 350
        $after = (Find-Button 'Share').Current
        $events = @(Outcomes)
        if (!$after.HasKeyboardFocus -or $events.Count -ne $count+1 -or
            $events[-1] -cne "postcard $index Cancelled") {throw 'Missing cancellation or focus return'}
        $cases += [ordered]@{
            mode=$mode;opened=$before.HasKeyboardFocus;flyout=$closeId
            openAfterEscape=$held;dismissal=$dismissal
            preview=$link;copied=$copied;beforeCount=$count
            returned=$after.HasKeyboardFocus;enabled=$after.IsEnabled;events=$events
        }
    }
    [ordered]@{build="$($os.CurrentBuild).$($os.UBR)";dpi=$dpi;cases=$cases;events=@(Outcomes)} |
        ConvertTo-Json -Depth 5 | Set-Content -Encoding UTF8 (Join-Path $dir 'session.json')
} finally {
    if (!$app.HasExited) { $null = $app.CloseMainWindow(); if (!$app.WaitForExit(2000)) { $app.Kill() } }
}
