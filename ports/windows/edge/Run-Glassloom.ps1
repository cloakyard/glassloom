#requires -Version 5.1
# Run from the signed-in desktop. See README.md for the ZIP and digest inputs.
param(
    [Parameter(Mandatory=$true)][ValidateNotNullOrEmpty()][string]$Package,
    [Parameter(Mandatory=$true)][ValidatePattern('^[A-Fa-f0-9]{64}$')][string]$ExpectedSha256,
    [switch]$Software,
    [switch]$Touch
)
$ErrorActionPreference = 'Stop'
$mode = if ($Software) { 'software' } else { 'default' }
if ($Touch) { $mode += '-touch' }
$tag = 'results-' + $mode + '-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fff')
$dest = (New-Item -ItemType Directory -Path (Join-Path $PSScriptRoot $tag)).FullName
$scratch = (New-Item -ItemType Directory -Path (Join-Path $env:TEMP ('Glassloom-' + [Guid]::NewGuid().ToString('N')))).FullName
$profilePath = Join-Path $scratch 'profile'
$script:seq = 0
$script:stage = 'setup'
$script:live = $true
$script:trace = [ordered]@{schema=1;mode=$mode;result='failed';atUTC=[DateTime]::UtcNow.ToString('s');steps=[ordered]@{};screens=@()}
$script:cdp = $null
$server = $null
$edge = $null
$utf8 = New-Object System.Text.UTF8Encoding($false)

function Update-Trace {
    $script:trace.stage = $script:stage
    $json = ConvertTo-Json -InputObject $script:trace -Depth 12
    [System.IO.File]::WriteAllText((Join-Path $dest 'result.json'),$json,$utf8)
}
function Invoke-EdgeCommand([string]$method, [hashtable]$parameters=@{}) {
    $script:seq++
    $payload = @{id=$script:seq;method=$method;params=$parameters} | ConvertTo-Json -Depth 10 -Compress
    $response = ConvertFrom-Json -InputObject ($script:cdp.Request($payload))
    if ($response.id -ne $script:seq -or $response.error) { throw ('Edge rejected ' + $method + ' (' + $response.error.message + ')') }
    return $response.result
}
function Read-Control([string]$command) {
    $script:stage = $command
    $expr = $probe + '(' + (ConvertTo-Json -InputObject $command -Compress) + ')'
    $response = Invoke-EdgeCommand 'Runtime.evaluate' @{expression=$expr;returnByValue=$true;awaitPromise=$true}
    if ($response.exceptionDetails) {
        if ($command -in @('search','query','editing','typed','returned')) {
            try { $script:trace.searchFailure = Read-Control 'searchFacts' } catch {}
            $script:stage = $command
        }
        throw ('Page probe failed at ' + $command)
    }
    return $response.result.value
}
function Test-State([string]$prefix,[string]$command) {
    $data = Read-Control $command
    $script:trace.steps[($prefix + '-' + $command)] = $data
    if ($data.status -and (-not $data.visible -or $data.status -notmatch '^(WebGPU|WebGL 2)')) { $script:live = $false }
    Write-Host ($prefix + ' ' + $command + ' ' + $data.status)
    Update-Trace
    return $data
}
function Save-View([string]$name) {
    $script:stage = $name + '-capture'
    $shot = Invoke-EdgeCommand 'Page.captureScreenshot' @{format='png';fromSurface=$true}
    $bytes = [Convert]::FromBase64String($shot.data)
    if ($bytes.Length -lt 250) { throw 'No screenshot returned' }
    $filename = $name + '.png'
    [IO.File]::WriteAllBytes((Join-Path $dest $filename), $bytes)
    $script:trace.screens += $filename
}
function Send-ControlClick([string]$name) {
    $point = Read-Control $name
    foreach ($action in @('mousePressed','mouseReleased')) {
        $null = Invoke-EdgeCommand 'Input.dispatchMouseEvent' @{type=$action;x=$point.x;y=$point.y;button='left';clickCount=1}
    }
}
function Send-ControlKey([string]$name,[int]$number) {
    foreach ($action in @('keyDown','keyUp')) {
        $null = Invoke-EdgeCommand 'Input.dispatchKeyEvent' @{type=$action;key=$name;code=$name;windowsVirtualKeyCode=$number;nativeVirtualKeyCode=$number}
    }
}
function Open-Example([string]$path,[string]$theme,[string]$motion) {
    $script:stage = $theme + '-load'
    $features = @(@{name='prefers-color-scheme';value=$theme})
    if ($motion) { $features += @{name='prefers-reduced-motion';value=$motion} }
    $null = Invoke-EdgeCommand 'Emulation.setEmulatedMedia' @{features=$features}
    # Navigate via a clean document to prevent a same-URL reload being sampled too early.
    $null = Invoke-EdgeCommand 'Page.navigate' @{url='about:blank'}
    $nav = Invoke-EdgeCommand 'Page.navigate' @{url=($baseUrl + $path)}
    if ($nav.errorText) { throw 'The package page did not load' }
    Start-Sleep -Milliseconds 400
}
try {
    Update-Trace
    $script:stage = 'package'
    # Hash and extract the same private copy, even when the ZIP is on a shared drive.
    $source = Get-Item -LiteralPath $Package
    if ($source -isnot [IO.FileInfo] -or $source.Extension -ne '.zip') { throw 'Expected a Glassloom Web ZIP file' }
    $archivePath = Join-Path $scratch 'package.zip'
    Copy-Item -LiteralPath $source.FullName -Destination $archivePath
    $hash = (Get-FileHash -Algorithm SHA256 -LiteralPath $archivePath).Hash.ToLowerInvariant()
    $script:trace.packageSHA256 = $hash
    if ($hash -ne $ExpectedSha256) { throw 'Glassloom Web ZIP SHA-256 mismatch' }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $unpacked = Join-Path $scratch 'unpacked'
    [System.IO.Compression.ZipFile]::ExtractToDirectory($archivePath,$unpacked)
    $site = Join-Path $unpacked 'glassloom-web'
    $modules = @(Get-ChildItem -LiteralPath $site -Directory | Where-Object { $_.Name -cmatch '^glassloom-[a-f0-9]{16}$' })
    if ($modules.Count -ne 1) { throw 'Expected one versioned Glassloom module directory' }
    $script:trace.module = $modules[0].Name
    foreach ($entry in @('index.html','app.mjs','explore.html','explore.mjs')) {
        $code = [IO.File]::ReadAllText((Join-Path $site $entry))
        if (-not $code.Contains('./' + $script:trace.module + '/')) { throw ('Module mismatch in ' + $entry) }
    }
    $script:stage = 'desktop'
    if ([Diagnostics.Process]::GetCurrentProcess().SessionId -eq 0) { throw 'Launch from a signed-in Windows desktop session' }
    $script:trace.psVersion = $PSVersionTable.PSVersion.ToString()
    $script:trace.arch = [Environment]::GetEnvironmentVariable('PROCESSOR_ARCHITECTURE','Machine')
    $os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
    $script:trace.windows = $os.DisplayVersion + ' ' + $os.CurrentBuild + '.' + $os.UBR
    $candidates = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe","$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe","$env:LOCALAPPDATA\Microsoft\Edge\Application\msedge.exe")
    $binary = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
    if (-not $binary) { throw 'Edge not found' }
    $script:trace.edge = (Get-Item -LiteralPath $binary).VersionInfo.ProductVersion
    $script:stage = 'loopback'
    Add-Type -Path (Join-Path $PSScriptRoot 'Loopback.cs')
    $probe = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'Probe.js'))
    $server = [GlassloomLoopback]::new($site)
    $baseUrl = 'http://127.0.0.1:' + $server.Port
    $script:stage = 'edge'
    $flags = @('--headless=new','--disable-background-networking','--disable-sync','--no-first-run','--no-default-browser-check','--no-proxy-server','--disable-component-update','--remote-debugging-address=127.0.0.1','--remote-debugging-port=0','--host-resolver-rules="MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"',('--user-data-dir="' + $profilePath + '"'))
    if ($Software) { $flags += @('--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-webgpu') }
    $flags += 'about:blank'
    $edge = Start-Process -FilePath $binary -ArgumentList $flags -PassThru
    $portFile = Join-Path $profilePath 'DevToolsActivePort'
    $http = [Net.WebClient]::new()
    $http.Proxy = $null
    $target = $null
    $deadline = [DateTime]::UtcNow.AddSeconds(30)
    while (-not $target -and [DateTime]::UtcNow -lt $deadline) {
        Start-Sleep -Milliseconds 200
        try {
            if (-not (Test-Path -LiteralPath $portFile)) { continue }
            $port = [int](Get-Content -LiteralPath $portFile -TotalCount 1)
            $pages = ConvertFrom-Json -InputObject ($http.DownloadString("http://127.0.0.1:$port/json/list"))
            $target = $pages | Where-Object { $_.type -eq 'page' -and $_.url -eq 'about:blank' } | Select-Object -First 1
        } catch { continue }
    }
    $http.Dispose()
    if (-not $target) { throw 'No temporary Edge page' }
    $script:stage = 'connect'
    $script:cdp = [GlassloomDevTools]::new($target.webSocketDebuggerUrl)
    $null = Invoke-EdgeCommand 'Runtime.enable'
    if ($Touch) {
        . (Join-Path $PSScriptRoot 'Touch.ps1')
        Test-Touch
    } else {
        $null = Invoke-EdgeCommand 'Emulation.setDeviceMetricsOverride' @{width=390;height=720;deviceScaleFactor=1;mobile=$false}
        foreach ($theme in @('light','dark')) {
            Open-Example '/index.html?glass' $theme
            $first = Test-State 'fader' $theme
            if ($first.value -ne 50 -or -not $first.secure) { throw 'Unexpected initial fader state' }
            if (-not (Read-Control 'focus')) { throw 'Slider focus failed' }
            Send-ControlKey 'ArrowRight' 39
            $null = Test-State $theme 'adjusted'
            Send-ControlClick 'auto'
            $auto = Test-State $theme 'automatic'
            Save-View ('fader-' + $theme)
            Send-ControlClick 'swap'
            $swap = Test-State $theme 'reversed'
            if (($auto.pixel -join ',') -eq ($swap.pixel -join ',')) { throw 'Backdrop stayed unchanged' }
            Save-View ('reversed-' + $theme)
        }
        Open-Example '/explore.html' 'light'
        $null = Test-State 'coast' 'coast'
        Send-ControlClick 'chooseRoute'
        $null = Test-State 'coast' 'route'
        Save-View 'coast-route'
        Send-ControlClick 'search'
        Send-ControlClick 'query'
        $null = Test-State 'coast' 'editing'
        $null = Invoke-EdgeCommand 'Input.insertText' @{text='Bay'}
        $null = Test-State 'coast' 'typed'
        Save-View 'coast-search'
        Send-ControlKey 'Enter' 13
        $null = Test-State 'coast' 'returned'
        Save-View 'coast-result'
    }
    $script:trace.exceptions = $script:cdp.Exceptions
    if ($script:trace.exceptions -ne 0) { throw 'Unexpected page exception' }
    $script:trace.result = if ($script:live) { 'passed' } else { 'fallback-only' }
    $script:stage = 'done'
} catch {
    $script:trace.error = $_.Exception.Message
    $script:trace.line = $_.InvocationInfo.ScriptLineNumber
    Write-Host ('Failed ' + $script:stage + ': ' + $_.Exception.Message)
} finally {
    Update-Trace
    if ($script:cdp) {
        try { $null = Invoke-EdgeCommand 'Browser.close' } catch {}
        $script:cdp.Dispose()
    }
    if ($edge -and -not $edge.HasExited -and -not $edge.WaitForExit(5000)) { $edge.Kill() }
    if ($server) { $server.Dispose() }
    Start-Sleep -Milliseconds 500
    Remove-Item -LiteralPath $scratch -Recurse -Force -ErrorAction SilentlyContinue
    Write-Host ($script:trace.result + ' ' + $dest)
}
if ($script:trace.result -eq 'failed') { exit 1 }
if ($script:trace.result -eq 'fallback-only') { exit 2 }
exit 0
