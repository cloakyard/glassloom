# Run only on a disposable interactive Windows desktop. Both examples consume
# all requests locally. The test never launches a browser or a Help Book.
param([Parameter(Mandatory=$true)][string]$Examples,
      [Parameter(Mandatory=$true)][string]$OutputDirectory,
      [ValidateSet("guide","calendar","help")][string]$Mode="help")
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes,System.Windows.Forms
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class HelpInput {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr dpi);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint flags, uint dx, uint dy, uint data, UIntPtr info);
    [DllImport("user32.dll")] public static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr info);
}
'@
$null = [HelpInput]::SetThreadDpiAwarenessContext([IntPtr](-4))
$dir = (New-Item -ItemType Directory -Path $OutputDirectory).FullName
$os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$env:GLASS_TRACE_FIXTURE = "1"

function Assert-Owner {
    if (!$handle -or $app.HasExited -or [HelpInput]::GetForegroundWindow() -ne $handle) {
        throw "Lost foreground in $profile"
    }
}
function Find-Control([string]$Name) {
    Assert-Owner
    $root = [Windows.Automation.AutomationElement]::FromHandle($handle)
    $nodes = $root.FindAll([Windows.Automation.TreeScope]::Descendants,[Windows.Automation.Condition]::TrueCondition)
    $matches = @($nodes | Where-Object {
        $_.Current.Name -ceq $Name -and $_.Current.ControlType -in @(
            [Windows.Automation.ControlType]::Button, [Windows.Automation.ControlType]::Hyperlink
        )
    })
    if ($matches.Count -gt 1) {throw "Ambiguous control $Name"}
    if ($matches.Count) {return $matches[0]}
}
function Send-Key([string]$Key) {
    Assert-Owner
    [System.Windows.Forms.SendKeys]::SendWait($Key)
    Start-Sleep -Milliseconds 190
}
function Invoke-Control([string]$Name) {
    $node = Find-Control $Name
    if (!$node -or !$node.Current.IsEnabled) {throw "Cannot invoke $Name"}
    $node.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
    Start-Sleep -Milliseconds 300
}
function Start-Press([string]$Name, [double]$Part=0.5) {
    $node = Find-Control $Name
    if (!$node -or !$node.Current.IsEnabled) {throw "Cannot click $Name"}
    $b = $node.Current.BoundingRectangle
    if ($b.IsEmpty -or ![HelpInput]::SetCursorPos(($b.X+$Part*$b.Width), ($b.Y+$b.Height/2))) {
        throw "Missing bounds for $Name"
    }
    Start-Sleep -Milliseconds 100
    Assert-Owner
    [HelpInput]::mouse_event(2,0,0,0,[UIntPtr]::Zero)
}
function Stop-Press {
    [HelpInput]::mouse_event(4,0,0,0,[UIntPtr]::Zero)
    Start-Sleep -Milliseconds 230
}
function Add-GuideStep([string]$Step) {
    $node = Find-Control 'Field notes'
    $current = $node.Current
    if (!$node -or $current.ControlType -ne $first.ControlType -or
        $current.BoundingRectangle -ne $first.BoundingRectangle) {throw "Guide replaced at $Step"}
    $url = ""
    $value = $null
    if ($node.TryGetCurrentPattern([Windows.Automation.ValuePattern]::Pattern, [ref]$value)) {
        if (!$value.Current.IsReadOnly) {throw "Editable guide at $Step"}
        $url = $value.Current.Value
    }
    $lines = @(Get-Content $log)
    $row = [ordered]@{
        step = $Step; enabled = $current.IsEnabled; url = $url
        opens = @($lines | Where-Object {$_ -like 'link opened *'}).Count
        samples = @($lines | Where-Object {$_ -like 'link sample *'}).Count
    }
    $steps.Add($row)
    Write-Output "$profile $Step $($row.opens) $($row.samples)"
}
function Test-Guide {
    $first = (Find-Control 'Field notes').Current
    Add-GuideStep start
    foreach ($step in 'changed-release','second-click','restored-release','enabled-release','repaint-release','press-release') {
        Start-Press 'Field notes'
        try {
            Start-Sleep -Milliseconds 140
            switch ($step) {
                'changed-release' {Send-Key 7; Add-GuideStep second}
                'restored-release' {Send-Key 1; Add-GuideStep first; Send-Key 7; Add-GuideStep restored}
                'enabled-release' {Send-Key 8; Add-GuideStep disabled; Send-Key 7; Add-GuideStep enabled}
                'repaint-release' {Send-Key 7; Add-GuideStep repaint}
                'press-release' {Invoke-Control 'Field notes'; Add-GuideStep press-during-hold}
            }
        } finally {Stop-Press}
        Add-GuideStep $step
    }
    Send-Key 1
    Invoke-Control 'Field notes'
    Add-GuideStep first-press
    (Find-Control 'Field notes').SetFocus()
    Start-Sleep -Milliseconds 220
    if (!(Find-Control 'Field notes').Current.HasKeyboardFocus) {throw "No keyboard focus"}
    Assert-Owner
    try {
        foreach ($name in 'space','repeat','replaced-repeat') {
            if ($name -eq 'replaced-repeat') {Send-Key 7}
            Assert-Owner
            [HelpInput]::keybd_event(32,57,0,[UIntPtr]::Zero)
            Start-Sleep -Milliseconds 160
            Add-GuideStep $name
        }
    } finally {[HelpInput]::keybd_event(32,57,2,[UIntPtr]::Zero)}
    Start-Sleep -Milliseconds 180
    Send-Key ' '
    Add-GuideStep fresh-space
    [ordered]@{
        name=$first.Name; role=$first.ControlType.ProgrammaticName
        size=@($first.BoundingRectangle.Width,$first.BoundingRectangle.Height); steps=$steps
    } | ConvertTo-Json -Depth 6 | Set-Content -Encoding UTF8 "$dir\$profile.json"
}

function Test-Calendar {
    $label='Calendar help'
    foreach ($step in 'start','press','press-again','done','click','escape','leading-click','click-done','open','dismiss','reopen','reinvoke','escape-repeated','retry','space-done') {
        switch ($step) {
            'press' {Invoke-Control $label}
            'press-again' {Invoke-Control $label}
            'done' {Invoke-Control 'Done'}
            'click' {Start-Press $label; Stop-Press}
            'escape' {Send-Key '{ESC}'}
            'leading-click' {Start-Press $label 0.15; Stop-Press}
            'click-done' {Start-Press 'Done' 0.75; Stop-Press}
            'open' {Start-Press $label; Stop-Press}
            'dismiss' {Start-Press $label; Stop-Press}
            'reopen' {Invoke-Control $label}
            'reinvoke' {Invoke-Control $label}
            'escape-repeated' {Send-Key '{ESC}'}
            'retry' {Send-Key ' '}
            'space-done' {Send-Key ' '}
        }
        Start-Sleep -Milliseconds 320
        $opener = Find-Control $label
        $done = Find-Control 'Done'
        if (!$opener) {throw "Lost Help at $step"}
        $box = $opener.Current.BoundingRectangle
        $focus = if ($opener.Current.HasKeyboardFocus) {'help'} elseif ($done -and $done.Current.HasKeyboardFocus) {'done'} else {'other'}
        $row = [ordered]@{
            step=$step; size=@($box.Width,$box.Height); role=$opener.Current.ControlType.ProgrammaticName
            focus=$focus; opened=[bool]$done
            activations=@(Get-Content $log | Where-Object { $_ -ceq $label }).Count
        }
        Write-Output "$profile $step $($row.activations) $focus $($row.opened)"
        $steps.Add($row)
    }
    $steps | ConvertTo-Json -Depth 5 | Set-Content -Encoding UTF8 "$dir\$profile.json"
}

$cases=[ordered]@{
    'guide-link'=@('--links')
    'guide-desktop'=@('--links','--guide')
    'guide-touch'=@('--links','--guide','--touch')
    'calendar-desktop'=@()
    'calendar-touch'=@('--touch')
}
$profiles = @()
foreach ($profile in $cases.Keys) {
    if ($Mode -ne 'help' -and $profile -notlike "$Mode-*") {continue}
    $guide = $profile -like 'guide-*'
    $program = if ($guide) {'button_sizes.exe'} else {'almanac.exe'}
    $log = Join-Path $dir "$profile.log"
    $launch = @{
        FilePath = (Resolve-Path (Join-Path $Examples $program)).Path
        RedirectStandardOutput = $log
        RedirectStandardError = (Join-Path $dir "$profile.err")
    }
    if ($cases[$profile].Length) {$launch.ArgumentList = $cases[$profile]}
    $app = Start-Process @launch -PassThru
    try {
        for ($i=0;$i -lt 100;$i++) {
            Start-Sleep -Milliseconds 150
            $app.Refresh()
            if ($app.HasExited) {throw "$profile exited early"}
            $handle = $app.MainWindowHandle
            if ($handle -ne [IntPtr]::Zero) {break}
        }
        if (!$handle) {throw "No window for $profile"}
        $null = [HelpInput]::SetForegroundWindow($handle)
        Start-Sleep -Milliseconds 850
        Assert-Owner
        $dpi = [HelpInput]::GetDpiForWindow($handle)
        if ($dpi -ne 96) {throw "Expected 96 DPI, got $dpi"}
        $steps = New-Object 'System.Collections.Generic.List[object]'
        if ($guide) {Test-Guide} else {Test-Calendar}
        $profiles += $profile
    } finally {
        if (!$app.HasExited) {
            $null = $app.CloseMainWindow()
            if (!$app.WaitForExit(2000)) {$app.Kill()}
        }
    }
}
[ordered]@{build="$($os.CurrentBuild).$($os.UBR)"; dpi=$dpi; profiles=$profiles} |
    ConvertTo-Json | Set-Content -Encoding UTF8 "$dir\host.json"
