# Requires a test copy of Lightbox with the F7/F8 source bindings.
function Record-Press([string]$name) {
    $event = Snapshot $name
    $event['picker'] = @(Named (Owner) 'Scanner').Count
    $event['changes'] = @(Get-Content $env:GLASS_LIGHTBOX_REPORT).Count
    $event
}
$rows = @(Record-Press 'start')
Click (Icon)
$scan = @(Named (Owner) 'Scan Document')
if ($scan.Count -ne 1 -or !$scan[0].Current.IsEnabled) {throw 'Missing Scan Document'}
$box = $scan[0].Current.BoundingRectangle
if (![TrayInput]::SetCursorPos(($box.X+$box.Width/2),($box.Y+$box.Height/2))) {throw 'Cursor failed'}
Start-Sleep -Milliseconds 240
$null = Owner
[TrayInput]::mouse_event(2,0,0,0,[UIntPtr]::Zero)
try {
    Start-Sleep -Milliseconds 250
    $rows += Record-Press 'held'
    Send-Key '{F7}'
    $rows += Record-Press 'offline'
    Send-Key '{F8}'
    $rows += Record-Press 'reconnected'
} finally { [TrayInput]::mouse_event(4,0,0,0,[UIntPtr]::Zero) }
Start-Sleep -Milliseconds 400
$rows += Record-Press 'released'
if ($rows[-1].controls['Scan Document']) {
    # Retry at the same point. A cancellation must not poison the next press.
    $null = Owner
    [TrayInput]::mouse_event(2,0,0,0,[UIntPtr]::Zero)
    try {
        Start-Sleep -Milliseconds 250
        $rows += Record-Press 'fresh'
    } finally { [TrayInput]::mouse_event(4,0,0,0,[UIntPtr]::Zero) }
    Start-Sleep -Milliseconds 450
    $rows += Record-Press 'activated'
}
[ordered]@{build="$($os.CurrentBuild).$($os.UBR)";dpi=$dpi;arch=$env:PROCESSOR_ARCHITECTURE;
    binary=(Get-FileHash $exe).Hash;steps=$rows} |
    ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 "$dir\revoke.json"
