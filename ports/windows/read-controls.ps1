# Inspect or operate only a control belonging to the supplied library window.
param([long]$Window, [ValidateSet("read","focus","select","invoke","value","clear","toggle","range")][string]$Operation = "read",
      [string]$Role, [string]$Name, [string]$Value, [int]$ClientX, [int]$ClientY, [switch]$Patterns, [string]$ButtonBounds,
      [switch]$Stream)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
if ($Stream) {
    # One local reader per example. Keep the UIA assemblies warm but get a
    # fresh root, focus and descendants on each request. Never accept code,
    # paths or mutating operations from the stream.
    $probe = $PSCommandPath
    while ($null -ne ($line = [Console]::ReadLine())) {
        $request = ConvertFrom-Json -InputObject $line
        $response = & $probe -Window $request.hwnd -ClientX $request.x -ClientY $request.y `
            -Patterns:([bool]$request.patterns) -ButtonBounds $request.buttons
        [Console]::WriteLine([string]$response)
    }
    return
}
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$element = [Windows.Automation.AutomationElement]
$root = $element::FromHandle([IntPtr]$Window)
function Describe($node) {
    $p = $node.Current
    $item = [ordered]@{ role = $p.ControlType.ProgrammaticName.Replace('ControlType.', '')
                        name = $p.Name; enabled = $p.IsEnabled }
    $bounds = $p.BoundingRectangle
    if (!$bounds.IsEmpty) {
        $item["rect"] = @([Math]::Round($bounds.X - $ClientX, 2), [Math]::Round($bounds.Y - $ClientY, 2),
                          [Math]::Round($bounds.Width, 2), [Math]::Round($bounds.Height, 2))
    }
    if ($Patterns) {
        $item["invoke"] = $node.GetCurrentPropertyValue([Windows.Automation.AutomationElement]::IsInvokePatternAvailableProperty)
        $item["expandCollapse"] = $node.GetCurrentPropertyValue([Windows.Automation.AutomationElement]::IsExpandCollapsePatternAvailableProperty)
    }
    $pattern = $null
    if ($node.TryGetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern, [ref]$pattern)) {
        $item["selected"] = $pattern.Current.IsSelected
        if ($p.ControlType -eq [Windows.Automation.ControlType]::TabItem) {
            $container = $pattern.Current.SelectionContainer
            if ($null -ne $container) { $item["container"] = $container.Current.ControlType.ProgrammaticName }
        }
    }
    if (!$p.IsPassword -and $node.TryGetCurrentPattern([Windows.Automation.ValuePattern]::Pattern, [ref]$pattern)) {
        $item["value"] = $pattern.Current.Value
    }
    if ($node.TryGetCurrentPattern([Windows.Automation.TogglePattern]::Pattern, [ref]$pattern)) {
        $item["toggle"] = $pattern.Current.ToggleState.ToString()
    }
    if ($node.TryGetCurrentPattern([Windows.Automation.RangeValuePattern]::Pattern, [ref]$pattern)) {
        $v = $pattern.Current
        $item["range"] = @{ value = $v.Value; min = $v.Minimum; max = $v.Maximum;
                            step = $v.SmallChange; page = $v.LargeChange; readOnly = $v.IsReadOnly }
    }
    if ($p.ControlType -in @([Windows.Automation.ControlType]::Group, [Windows.Automation.ControlType]::Tab) -and
        $node.TryGetCurrentPattern([Windows.Automation.SelectionPattern]::Pattern, [ref]$pattern)) {
        $item["selection"] = @($pattern.Current.GetSelection() | ForEach-Object { $_.Current.Name })
    }
    $item
}
if ($ButtonBounds) {
    $byRole = [Windows.Automation.PropertyCondition]::new($element::ControlTypeProperty, [Windows.Automation.ControlType]::Button)
    $buttons = foreach ($buttonName in ($ButtonBounds -split ',')) {
        $byName = [Windows.Automation.PropertyCondition]::new($element::NameProperty, $buttonName)
        $match = $root.FindAll([Windows.Automation.TreeScope]::Descendants, [Windows.Automation.AndCondition]::new($byName, $byRole))
        if ($match.Count -ne 1) { throw "Expected one '$buttonName' button" }
        $p = $match.Item(0).Current
        $b = $p.BoundingRectangle
        if ($b.IsEmpty) { throw "Missing bounds for '$buttonName'" }
        @{name=$p.Name; role="Button"; enabled=$p.IsEnabled; rect=@(($b.X-$ClientX), ($b.Y-$ClientY), $b.Width, $b.Height)}
    }
    @{ controls = @($buttons) } | ConvertTo-Json -Depth 4 -Compress
    return
}
$nodes = $root.FindAll([Windows.Automation.TreeScope]::Descendants,
                       [Windows.Automation.Automation]::ControlViewCondition)
if ($Operation -ne "read") {
    $targets = @($nodes | Where-Object {
        $_.Current.Name -eq $Name -and $_.Current.ControlType.ProgrammaticName -eq ("ControlType." + $Role)
    })
    if ($targets.Count -ne 1) { throw "Expected one $Role '$Name', found $($targets.Count)" }
    $node = $targets[0]
    switch ($Operation) {
        "focus" { $node.SetFocus() }
        "select" { $node.GetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern).Select() }
        "invoke" { $node.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke() }
        "value" { $node.GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).SetValue($Value) }
        "toggle" { $node.GetCurrentPattern([Windows.Automation.TogglePattern]::Pattern).Toggle() }
        "range" { $node.GetCurrentPattern([Windows.Automation.RangeValuePattern]::Pattern).SetValue(
            [double]::Parse($Value, [Globalization.CultureInfo]::InvariantCulture)) }
        "clear" { $node.GetCurrentPattern([Windows.Automation.ValuePattern]::Pattern).SetValue("") }
    }
    return
}
$focusedNode = $null
$focus = $element::FocusedElement
$walker = [Windows.Automation.TreeWalker]::RawViewWalker
for ($ancestor = $focus; $null -ne $ancestor; $ancestor = $walker.GetParent($ancestor)) {
    if ([Windows.Automation.Automation]::Compare($ancestor, $root)) { $focusedNode = Describe $focus; break }
}
$report = [ordered]@{
    root = Describe $root
    focused = $focusedNode
    controls = @(foreach ($node in $nodes) { Describe $node })
}
$report | ConvertTo-Json -Depth 4 -Compress
