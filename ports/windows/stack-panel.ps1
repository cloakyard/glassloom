# Run the stacks example in an interactive Windows desktop. Only the app
# launched by this script receives keystrokes. Exit if focus moves elsewhere.
param([Parameter(Mandatory=$true)][string]$Executable,
      [Parameter(Mandatory=$true)][string]$OutputDirectory)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes,System.Windows.Forms,System.Drawing
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class StackWindow {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h, ref long p);
    [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr dpi);
}
'@
$null = [StackWindow]::SetThreadDpiAwarenessContext([IntPtr](-4))
$null = New-Item -ItemType Directory -Path $OutputDirectory
$os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
function Get-PanelChildren {
    $root = [Windows.Automation.AutomationElement]::FromHandle($handle)
    $root.FindAll([Windows.Automation.TreeScope]::Descendants,
        [Windows.Automation.Condition]::TrueCondition) | Where-Object {
            $_.Current.Name -in $names
        }
}
function Save-PanelState([string]$Step) {
    Start-Sleep -Milliseconds 250
    $controls = @(foreach ($child in Get-PanelChildren) {
        $item = $child.Current
        $box = $item.BoundingRectangle
        if ($fields) {
            $value = $child.GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).Current.Value
        } else {
            $value = [int]$child.GetCurrentPattern([Windows.Automation.TogglePattern]::Pattern).Current.ToggleState
        }
        [ordered]@{name=$item.Name; role=$item.ControlType.ProgrammaticName; value=[string]$value;
            focused=$item.HasKeyboardFocus; enabled=$item.IsEnabled;
            bounds=@(($box.X-$left), ($box.Y-$top), $box.Width, $box.Height)}
    })
    if ($controls.Count -ne 2) { throw "Missing stack controls in $Step" }
    if ([StackWindow]::GetForegroundWindow() -ne $handle) { throw 'Stack window lost focus' }
    $panel = [Drawing.Bitmap]::new(520,352)
    $graphics = [Drawing.Graphics]::FromImage($panel)
    try {
        $graphics.CopyFromScreen($left,$top,0,0,$panel.Size)
        $panel.Save((Join-Path $OutputDirectory "$kind-$Step.png"),[Drawing.Imaging.ImageFormat]::Png)
    } finally {
        $graphics.Dispose()
        $panel.Dispose()
    }
    $null = $states.Add([ordered]@{step=$Step;controls=$controls})
}
function Send-PanelKey([string]$Keys) {
    if ([StackWindow]::GetForegroundWindow() -ne $handle) { throw 'Stack window lost focus' }
    [Windows.Forms.SendKeys]::SendWait($Keys)
}
foreach ($fields in @($false,$true)) {
    $states = [System.Collections.ArrayList]::new()
    $options = @{FilePath=$Executable;PassThru=$true}
    if ($fields) {
        $names = @('Enter name','Enter city')
        $options.ArgumentList = '--focus-study'
        $kind = 'fields'
    } else {
        $names = @('Show previews','Play sounds')
        $kind = 'switches'
    }
    $app = Start-Process @options
    try {
        for ($i=0; $i -lt 80; $i++) {
            Start-Sleep -Milliseconds 125
            $app.Refresh()
            if ($app.HasExited) { throw "Stacks exited with $($app.ExitCode)" }
            $handle = $app.MainWindowHandle
            if ($handle -ne [IntPtr]::Zero) { break }
        }
        if ($handle -eq [IntPtr]::Zero) { throw 'Missing stacks window' }
        $null = [StackWindow]::SetForegroundWindow($handle)
        $dpi = [StackWindow]::GetDpiForWindow($handle)
        if ($dpi -ne 96) { throw 'Run at 100% scale' }
        [long]$origin = 0
        if (![StackWindow]::ClientToScreen($handle,[ref]$origin)) { throw 'Missing client origin' }
        $left = [BitConverter]::ToInt32([BitConverter]::GetBytes($origin),0)
        $top = [BitConverter]::ToInt32([BitConverter]::GetBytes($origin),4)
        for ($i=0; $i -lt 40; $i++) {
            Start-Sleep -Milliseconds 150
            if (@(Get-PanelChildren).Count -eq 2) { break }
        }
        Save-PanelState 'initial'
        if ($fields) {
            @(Get-PanelChildren)[0].SetFocus()
            Save-PanelState 'focus-first'
            Send-PanelKey 'a'
            Save-PanelState 'type-first'
            Send-PanelKey '{TAB}'
            Save-PanelState 'tab'
            Send-PanelKey 'b'
            Save-PanelState 'type-second'
            Send-PanelKey '+{TAB}'
            Save-PanelState 'backtab'
        } else {
            foreach ($index in 0,1) {
                $child = @(Get-PanelChildren)[$index]
                $child.GetCurrentPattern([Windows.Automation.TogglePattern]::Pattern).Toggle()
                Save-PanelState "press-$index"
            }
        }
        $record = [ordered]@{build="$($os.CurrentBuild).$($os.UBR)"; dpi=$dpi; fields=$fields; states=$states}
        $record | ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 (Join-Path $OutputDirectory "$kind.json")
    } finally {
        if (!$app.HasExited) { $null = $app.CloseMainWindow() }
        if (!$app.WaitForExit(3000)) { $app.Kill() }
        $app.Dispose()
    }
}
