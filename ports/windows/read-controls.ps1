# Observe UI Automation without moving focus or invoking actions.
param([long]$Window)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$element = [Windows.Automation.AutomationElement]
$root = $element::FromHandle([IntPtr]$Window)
$focus = $element::FocusedElement
function Describe($node) {
    $p = $node.Current
    [ordered]@{ role = $p.ControlType.ProgrammaticName.Replace('ControlType.', '')
                name = $p.Name
                enabled = $p.IsEnabled }
}
$nodes = $root.FindAll([Windows.Automation.TreeScope]::Descendants,
                       [Windows.Automation.Automation]::ControlViewCondition)
$report = [ordered]@{
    root = Describe $root
    focused = if ($null -ne $focus -and $focus.Current.ProcessId -eq $root.Current.ProcessId) { Describe $focus }
    controls = @(foreach ($node in $nodes) { Describe $node })
}
$report | ConvertTo-Json -Depth 4 -Compress
