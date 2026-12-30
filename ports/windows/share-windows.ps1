# Interactive, English Windows 11 test desktop only. Default mode never invokes a share target.
# The single Copy link case requires an empty or plain-text clipboard.
# -ReviewMotion -ReduceMotion temporarily disables client animations for the
# test session. No profile write or broadcast. Only use on a disposable desktop.
param([Parameter(Mandatory=$true)][string]$Executable,
      [Parameter(Mandatory=$true)][string]$OutputDirectory,
      [switch]$TestReceiver,
      [switch]$ExternalEscape,
      [switch]$ReviewMotion,
      [switch]$ReduceMotion)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName WindowsBase,UIAutomationClient,UIAutomationTypes,System.Windows.Forms
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class ShareWindow {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr dpi);
    [DllImport("user32.dll")] public static extern short GetAsyncKeyState(int key);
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
if ($TestReceiver) {
    # Reading the inactive owner can stall the shell. Cache only the sender
    # identity and keep the old and new values from UIA's IsEnabled event.
    Add-Type -ReferencedAssemblies @([Windows.Automation.AutomationElement].Assembly.Location,[Windows.Automation.AutomationProperty].Assembly.Location,[Windows.Rect].Assembly.Location,'System.dll','System.Core.dll') -TypeDefinition @'
using System;
using System.Windows.Automation;
public static class ShareObserver {
    private static int transitions;
    private static volatile bool invalid;
    private static void OnEvent(object sender, AutomationPropertyChangedEventArgs e) {
        try {
            AutomationElement node = (AutomationElement)sender;
            if(node.Cached.Name=="Share" && node.Cached.ControlType == ControlType.Button) {
                if ((bool)e.OldValue || !(bool)e.NewValue) {
                    invalid = true;
                } else {
                    System.Threading.Interlocked.Increment(ref transitions);
                }
            }
        } catch (Exception) {invalid = true;}
    }
    public static int Count() {
        if (invalid) throw new InvalidOperationException("Unexpected Share accessibility transition");
        return System.Threading.Volatile.Read(ref transitions);
    }
    public static void Watch(AutomationElement window) {
        CacheRequest req = new CacheRequest();
        req.Add(AutomationElement.NameProperty);
        req.Add(AutomationElement.ControlTypeProperty);
        req.AutomationElementMode=AutomationElementMode.None;
        using(req.Activate()){
            Automation.AddAutomationPropertyChangedEventHandler(window,TreeScope.Subtree,OnEvent,AutomationElement.IsEnabledProperty);
        }
    }
}
'@
}
$modes = 'l','t','copy','t','escape-link','escape-text'
if ($ReduceMotion -and !$ReviewMotion) {throw 'Use -ReduceMotion only with -ReviewMotion'}
if ($ReviewMotion) {
    if ($TestReceiver -or $ExternalEscape) {throw 'Use one study at a time'}
    Add-Type -AssemblyName System.Drawing
    Add-Type -ReferencedAssemblies System.Drawing,System.dll -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Threading;
public static class ShareMotion {
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr h, [Out] int[] rect);
    [DllImport("user32.dll")] static extern bool ClientToScreen(IntPtr h, ref Point p);
    [DllImport("user32.dll")] static extern void keybd_event(byte vk,byte scan,uint flags,UIntPtr info);
    [DllImport("user32.dll", EntryPoint="SystemParametersInfoW")]
    static extern bool GetSetting(uint action, uint parameter, out int value, uint flags);
    [DllImport("user32.dll", EntryPoint="SystemParametersInfoW")]
    static extern bool SetSetting(uint action, uint parameter, IntPtr value, uint flags);
    public static bool Enabled() {
        int enabled;
        if (!GetSetting(0x1042,0,out enabled,0)) throw new Exception("Cannot read client animations");
        return enabled!=0;
    }
    public static void Animations(bool enabled) {
        if (!SetSetting(0x1043,0,enabled ? new IntPtr(1) : IntPtr.Zero,0) || Enabled()!=enabled)
            throw new Exception("Client animations did not change as requested");
    }

    // Read one column of the Postcard client, without recording any desktop pixels.
    // Keep changed frames and a final sample to detect a missing redraw.
    public static int[][] Measure(IntPtr window, byte key) {
        var size = new int[4];
        var origin = new Point(20,0);
        if (!GetClientRect(window,size) || size[2]!=640 || size[3]!=480 ||
            !ClientToScreen(window,ref origin)) throw new Exception("Expected a 640 x 480 client");
        var rows = new List<int[]>();
        using (var pixels = new Bitmap(1,460))
        using (var g = Graphics.FromImage(pixels)) {
            var clock = Stopwatch.StartNew();
            do {
                if(GetForegroundWindow()!=window) throw new Exception("Lost foreground");
                g.CopyFromScreen(origin,Point.Empty,pixels.Size);
                int ms = (int)clock.ElapsedMilliseconds;
                int background = pixels.GetPixel(0,110).R;
                int face = pixels.GetPixel(0,415).R;
                int edge = 460;
                for (int y=180; y<460; y++) {
                    if (Math.Abs(pixels.GetPixel(0,y).R-background)>=12) {edge=y; break;}
                }
                if (rows.Count==0) {
                    clock.Restart();
                    ms=0;
                    keybd_event(key,0,0,UIntPtr.Zero);
                    keybd_event(key,0,2,UIntPtr.Zero);
                }
                var last = rows.Count==0 ? null : rows[rows.Count-1];
                if (last==null || last[1]!=background || last[2]!=face || last[3]!=edge || (ms>=950 && last[0]<950))
                    rows.Add(new int[]{ms,background,face,edge});
                Thread.Sleep(4);
            } while(clock.ElapsedMilliseconds<1000);
        }
        return rows.ToArray();
    }
}
'@
}
if ($ExternalEscape) {
    if ($TestReceiver) {throw 'Use one study at a time'}
    $modes = 'escape-link','escape-text'
}
if ($TestReceiver) {
    $package = Get-AppxPackage -Name Glassloom.PostcardReceipt
    if ($package.PackageFullName -cne 'Glassloom.PostcardReceipt_0.3.0.1_arm64__eqpb9k7x3mn58') {
        throw 'Install the local ARM64 Postcard Receipt test package first'
    }
    $folder = Join-Path $env:LOCALAPPDATA "Packages\$($package.PackageFamilyName)\LocalState"
    $receipt = Join-Path $folder 'receipt.txt'
    $done = Join-Path $folder 'completed.txt'
    $failure = Join-Path $folder 'failure.txt'
    $modes = 'receive-link','receive-text','l','receive-text','receive-link','t'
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
    if ($TestReceiver) {[ShareObserver]::Watch([Windows.Automation.AutomationElement]::FromHandle($handle))}
    $url='https://example.org/trails?bay=west&stop=jetty#sunset'
    if ($ReviewMotion) {
        if ($dpi -ne 96) {throw 'Expected 96 DPI'}
        $original = [ShareMotion]::Enabled()
        if (!$original -and !$ReduceMotion) {throw 'Use -ReduceMotion on this desktop'}
        try {
            if ($original -and $ReduceMotion) {[ShareMotion]::Animations($false)}
            $animations = [ShareMotion]::Enabled()
            foreach ($key in 't','l','t','l') {
                Send-Input $handle $key
                if (!(Find-Button 'Share').Current.HasKeyboardFocus) {throw 'Missing focus on Share'}
                $open = [ShareMotion]::Measure($handle,32)
                if (@(Outcomes).Count -ne $cases.Count) {throw 'Premature completion'}
                $close = [ShareMotion]::Measure($handle,27)
                $index = if ($key -eq 'l') {3} else {2}
                $events = @(Outcomes)
                $button = (Find-Button 'Share').Current
                if (!$button.HasKeyboardFocus -or !$button.IsEnabled -or $events.Count -ne $cases.Count+1 -or
                    $events[-1] -cne "postcard $index Cancelled") {throw 'Missing Escape cancellation or focus return'}
                $cases += [ordered]@{mode=$key;opened=$open;closed=$close;returned=$button.HasKeyboardFocus;events=$events}
            }
            if ([ShareMotion]::Enabled() -ne $animations) {throw 'Motion preference changed'}
        } finally {
            if ($original -and $ReduceMotion) {[ShareMotion]::Animations($original)}
        }
        $modes = @()
    }
    foreach ($mode in $modes) {
        $receive = $TestReceiver -and $mode -like 'receive-*'
        if ($TestReceiver) {
            foreach ($file in $receipt,$done,$failure) {
                if (Test-Path $file) {Remove-Item -LiteralPath $file}
            }
        }
        $index = if ($mode -in @('t','escape-text','receive-text')) {2} else {3}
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
        if ($TestReceiver -and [ShareObserver]::Count() -ne $count) {throw 'Unexpected early enable event'}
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
        if (@(Outcomes).Count -ne $count) {throw 'Unexpected callback while flyout is open'}
        $escape = $mode -like 'escape-*'
        $held = 0
        $cycles = 0
        if ($escape) {
            # Probe the system dialog itself. This Windows build keeps it
            # open, so record each observation and use only its Close button.
            $close[0].SetFocus()
            Start-Sleep -Milliseconds 350
            Assert-Focus $shell
            if (!$close[0].Current.HasKeyboardFocus) {throw 'Missing keyboard focus on Close'}
            for ($press=0;$press -lt 2;$press++) {
                Assert-Focus $shell
                if ($ExternalEscape) {
                    # Only signal readiness after the foreground and focus checks.
                    $ready = Join-Path $dir "ready-$mode-$press"
                    if ([ShareWindow]::GetAsyncKeyState(27) -lt 0) {throw 'Escape held before trial'}
                    Set-Content $ready -Value 'ready' -NoNewline -Encoding ASCII
                    try {
                        $timer = [Diagnostics.Stopwatch]::StartNew()
                        while ([ShareWindow]::GetAsyncKeyState(27) -ge 0) {
                            Assert-Focus $shell
                            if ($timer.Elapsed.TotalSeconds -gt 20) {throw 'No Escape down'}
                            Start-Sleep -Milliseconds 8
                        }
                        while ([ShareWindow]::GetAsyncKeyState(27) -lt 0) {
                            if ($timer.Elapsed.TotalSeconds -gt 23) {throw 'No Escape up'}
                            Start-Sleep -Milliseconds 8
                        }
                    } finally {
                        Remove-Item -LiteralPath $ready
                    }
                } else {
                    try {
                        [ShareWindow]::keybd_event(27,1,0,[UIntPtr]::Zero)
                        Start-Sleep -Milliseconds 80
                    } finally {
                        [ShareWindow]::keybd_event(27,1,2,[UIntPtr]::Zero)
                    }
                }
                $cycles++
                Start-Sleep -Milliseconds 1200
                if ((Foreground) -ne $shell) {break}
                if (@(Outcomes).Count -ne $count -or !$close[0].Current.IsEnabled) {
                    throw 'Unexpected completion or missing Close while probing Escape'
                }
                $held++
            }
        }
        $dismissal = 'Escape'
        if ($receive) {
            # The share target list can finish loading after the preview.
            for ($i=0; $i -lt 60; $i++) {
                Assert-Focus $shell
                $targets = @(Nodes $shell | Where-Object {
                    $_.Current.ControlType -eq [Windows.Automation.ControlType]::ListItem -and
                    $_.Current.Name -ceq 'Postcard Receipt' -and $_.Current.ClassName -ceq 'GridViewItem'
                })
                if ($targets.Count -gt 0) {break}
                Start-Sleep -Milliseconds 150
            }
            if ($targets.Count -ne 1 -or !$targets[0].Current.IsEnabled) {throw 'Missing local test receiver'}
            $target = $targets[0]
            Assert-Focus $shell
            if (@(Outcomes).Count -ne $count) {throw 'Completed before choosing a destination'}
            $target.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern).Invoke()
            $dismissal = 'Postcard Receipt'
            for ($i=0; $i -lt 150 -and !(Test-Path $done); $i++) {
                if (Test-Path $failure) {throw (Get-Content $failure -Raw)}
                Start-Sleep -Milliseconds 100
            }
            if (!(Test-Path $done) -or (Get-Content $done -Raw) -cne 'reported') {throw "No receipt after selection. Events: $(Outcomes)"}
            $received = @(Get-Content -Encoding UTF8 $receipt)
            $wanted = if ($index -eq 3) {$url} else {'Meet at the jetty at 7 ' + [char]0x2022 + ' bring tea & a map.'}
            $typed = if ($index -eq 3) {$url} else {''}
            if ($received.Count -ne 2 -or $received[0] -cne $wanted -or $received[1] -cne $typed) {throw 'Wrong receiver payload'}
        } elseif (!$escape -or $held -eq 2) {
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
        $expected = if ($receive) {'HandedOff'} else {'Cancelled'}
        if (!$after.HasKeyboardFocus -or !$after.IsEnabled -or $events.Count -ne $count+1 -or
            $events[-1] -cne "postcard $index $expected") {throw "Missing $expected or focus return. Events: $events"}
        if ($TestReceiver -and !$receive -and ((Test-Path $done) -or (Test-Path $receipt) -or (Test-Path $failure))) {throw 'Delivery on cancellation'}
        $cases += [ordered]@{
            mode=$mode;opened=$before.HasKeyboardFocus;flyout=$closeId
            openAfterEscape=$held;dismissal=$dismissal
            preview=$link;copied=$copied;beforeCount=$count
            returned=$after.HasKeyboardFocus;enabled=$after.IsEnabled;events=$events
        }
        if ($TestReceiver) {
            for ($i=0; $i -lt 40 -and [ShareObserver]::Count() -eq $count; $i++) {
                Start-Sleep -Milliseconds 50
            }
            $cases[-1].reenabled = [ShareObserver]::Count()
            if ($cases[-1].reenabled -ne $count+1) {throw 'Expected one UIA disabled-to-enabled event'}
        }
        if ($ExternalEscape) {$cases[-1].keyCycles = $cycles}
        if ($receive) {
            $cases[-1].receivedText = $received[0].ToString()
            $cases[-1].receivedLink = $received[1].ToString()
        }
    }
    $report = [ordered]@{build="$($os.CurrentBuild).$($os.UBR)";dpi=$dpi;cases=$cases;events=@(Outcomes)}
    if ($ReviewMotion) {
        $report.animations = $animations
        $report.restored = [ShareMotion]::Enabled() -eq $original
    }
    $report | ConvertTo-Json -Depth 6 | Set-Content -Encoding UTF8 (Join-Path $dir 'session.json')
} finally {
    if (!$app.HasExited) { $null = $app.CloseMainWindow(); if (!$app.WaitForExit(2000)) { $app.Kill() } }
}
