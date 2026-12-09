# Query or select text through the public provider of the two-field example.
param([long]$Window, [string]$Operation = "read", [int]$Start = 0, [int]$Length = 0)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$root = [Windows.Automation.AutomationElement]::FromHandle([IntPtr]$Window)
$nodes = $root.FindAll([Windows.Automation.TreeScope]::Descendants, [Windows.Automation.Automation]::ControlViewCondition)
function Field([string]$name) {
    $items = @($nodes | Where-Object { $_.Current.Name -eq $name -and $_.Current.ControlType -eq [Windows.Automation.ControlType]::Edit })
    if ($items.Count -ne 1) { throw "Expected one edit field named '$name'" }
    $items[0]
}
$plain = Field 'Enter name'
$masked = Field 'Enter password'
$text = $plain.GetCurrentPattern([Windows.Automation.TextPattern]::Pattern)
$document = $text.DocumentRange
$endpoint = [Windows.Automation.Text.TextPatternRangeEndpoint]
$unit = [Windows.Automation.Text.TextUnit]
if ($Operation -eq 'select' -or $Operation -eq 'word') {
    $range = $document.Clone()
    $range.MoveEndpointByRange($endpoint::End, $range, $endpoint::Start)
    if ($range.MoveEndpointByUnit($endpoint::Start, $unit::Character, $Start) -ne $Start) { throw "Invalid start" }
    if ($Operation -eq 'word') { $range.ExpandToEnclosingUnit($unit::Word) }
    elseif ($range.MoveEndpointByUnit($endpoint::End, $unit::Character, $Length) -ne $Length) { throw "Invalid length" }
    $range.Select()
    return
}
$ranges = $text.GetSelection()
if ($ranges.Count -ne 1) { throw "Expected a single selection" }
$selected = $ranges[0]
$prefix = $document.Clone()
$prefix.MoveEndpointByRange($endpoint::End, $selected, $endpoint::Start)
$rangeBounds = @($selected.GetBoundingRectangles() | ForEach-Object {
    [ordered]@{ x = $_.X - $plain.Current.BoundingRectangle.X; y = $_.Y - $plain.Current.BoundingRectangle.Y; w = $_.Width; h = $_.Height }
})
$dummy = $null
[ordered]@{
    value = $document.GetText(-1); selected = $selected.GetText(-1); start_utf16 = $prefix.GetText(-1).Length
    clipboard_preserved = if ($masked.Current.HasKeyboardFocus) {
        Add-Type -AssemblyName PresentationCore
        [Windows.Clipboard]::GetText() -ceq ("a" + [char]::ConvertFromUtf32(0x1f30a) + "e" + [char]0x0301 + " lake")
    } else { $null }
    rectangles = $rangeBounds; focus = [Windows.Automation.AutomationElement]::FocusedElement.Current.Name
    password = [ordered]@{ protected = $masked.Current.IsPassword
        has_text_pattern = $masked.TryGetCurrentPattern([Windows.Automation.TextPattern]::Pattern, [ref]$dummy)
        has_value_pattern = $masked.TryGetCurrentPattern([Windows.Automation.ValuePattern]::Pattern, [ref]$dummy)
        children = $masked.FindAll([Windows.Automation.TreeScope]::Descendants, [Windows.Automation.Condition]::TrueCondition).Count }
} | ConvertTo-Json -Depth 4 -Compress
