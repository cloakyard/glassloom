# Probe Narrator's own last-spoken phrase on a disposable Actions desktop.
param([string]$Executable, [string]$OutputFile)
$ErrorActionPreference = "Stop"
if ($env:GITHUB_ACTIONS -ne "true" -or $env:GLASSLOOM_DISPOSABLE_DESKTOP -ne "1") {
    throw "Run the speech probe only in the disposable Windows workflow."
}
$exe = Join-Path $env:windir 'System32/Narrator.exe'
$report = [ordered]@{ installed = (Test-Path $exe); started = $false; phrases = [ordered]@{} }
$app = $null
$narrator = $null
try {
    if (!$report.installed) { $report.status = "Narrator executable unavailable"; return }
    if (Get-Process -Name Narrator -ErrorAction SilentlyContinue) { $report.status = "Narrator already in use"; return }
    Add-Type -Name Keys -Namespace Probe -MemberDefinition @'
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern void keybd_event(byte key, byte scan, uint flags, System.UIntPtr info);
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern System.IntPtr GetForegroundWindow();
[System.Runtime.InteropServices.DllImport("user32.dll")] public static extern bool SetForegroundWindow(System.IntPtr hwnd);
[System.Runtime.InteropServices.DllImport("winmm.dll")] public static extern uint waveOutGetNumDevs();
'@
    function Chord([byte[]]$keys) {
        foreach ($key in $keys) {
            $flags = if ($key -eq 0x2d) { 1 } else { 0 }
            [Probe.Keys]::keybd_event($key, 0, $flags, [UIntPtr]::Zero)
            Start-Sleep -Milliseconds 45
        }
        for ($i = $keys.Length - 1; $i -ge 0; $i--) {
            $flags = if ($keys[$i] -eq 0x2d) { 3 } else { 2 }
            [Probe.Keys]::keybd_event($keys[$i], 0, $flags, [UIntPtr]::Zero)
        }
    }
    Start-Service Audiosrv -ErrorAction SilentlyContinue
    $report.audio_service = (Get-Service Audiosrv).Status.ToString()
    $report.wave_output_devices = [Probe.Keys]::waveOutGetNumDevs()
    $narrator = Start-Process $exe -PassThru
    Start-Sleep -Seconds 5
    $report.started = [bool](Get-Process -Name Narrator -ErrorAction SilentlyContinue)
    if (!$report.started) { $report.status = "Narrator exited during startup"; return }
    $start = New-Object Diagnostics.ProcessStartInfo
    $start.FileName = (Resolve-Path $Executable).Path
    $start.UseShellExecute = $false
    $start.CreateNoWindow = $true
    $app = [Diagnostics.Process]::Start($start)
    $shell = New-Object -ComObject WScript.Shell
    for ($i = 0; $i -lt 25; $i++) {
        Start-Sleep -Milliseconds 200
        $app.Refresh()
        if ($app.MainWindowTitle -eq "Place Library") { break }
    }
    $report.library_window = $app.MainWindowTitle
    if ($report.library_window -ne 'Place Library') { $report.status = "Could not find the owned library window"; return }
    foreach ($name in @('Find places','Places')) {
        $role = if ($name -ceq 'Find places') { 'Edit' } else { 'Tree' }
        for ($i = 0; $i -lt 10 -and [Probe.Keys]::GetForegroundWindow() -ne $app.MainWindowHandle; $i++) {
            $null = $shell.AppActivate('Place Library')
            $null = [Probe.Keys]::SetForegroundWindow($app.MainWindowHandle)
            Start-Sleep -Milliseconds 200
        }
        & "$PSScriptRoot/read-controls.ps1" $app.MainWindowHandle.ToInt64() 'focus' $role $name
        Start-Sleep -Seconds 1
        $sentinel = [guid]::NewGuid().ToString()
        Set-Clipboard $sentinel
        if ([Probe.Keys]::GetForegroundWindow() -ne $app.MainWindowHandle) {
            $report.status = "Narrator did not leave the library in front"; return
        }
        Chord @(0x2d, 0x09)  # Read the current item.
        Start-Sleep -Seconds 2
        Chord @(0x2d, 0x11, 0x58)  # Copy the last phrase.
        Start-Sleep -Milliseconds 700
        $phrase = Get-Clipboard -Raw
        # Only retain an utterance naming the requested fixture control.
        $report.phrases[$name] = if ($phrase -and $phrase -ne $sentinel -and
            $phrase -match [regex]::Escape($name) -and !($role -eq 'Tree' -and $phrase -match 'Find places')) {
            $phrase.Trim()
        } else { $null }
    }
    $report.status = if ($report.phrases['Find places'] -and $report.phrases['Places']) {
        "Captured field and list phrases"
    } else { "No complete field and list speech readback" }
} catch {
    $report.status = "Speech probe error: " + $_.Exception.Message
} finally {
    if ($app -and !$app.HasExited) { $app.Kill() }
    if ($narrator) { Get-Process -Name Narrator -ErrorAction SilentlyContinue | Stop-Process }
    $report | ConvertTo-Json -Depth 4 | Set-Content -Encoding utf8 $OutputFile
    $report.status
}
