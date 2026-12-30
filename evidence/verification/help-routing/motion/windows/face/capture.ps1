# Use a fresh Windows PowerShell process on an idle interactive desktop.
param([Parameter(Mandatory=$true)][string]$Executable,
      [Parameter(Mandatory=$true)][string]$OutputDirectory)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes,System.Drawing
Add-Type -ReferencedAssemblies System.Drawing,System.dll -TypeDefinition @'
using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
public sealed class Client : IDisposable {
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr h, [Out] int[] rect);
    [DllImport("user32.dll")] static extern bool ClientToScreen(IntPtr h, ref Point p);
    [DllImport("user32.dll")] static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] static extern void mouse_event(uint flags,uint x,uint y,uint n,UIntPtr i);
    [DllImport("user32.dll")] static extern void keybd_event(byte vk,byte scan,uint flags,UIntPtr info);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr dpi);
    readonly IntPtr window;
    readonly Stopwatch clock=Stopwatch.StartNew();
    readonly Bitmap bitmap=new Bitmap(352,320);
    readonly byte[] raw=new byte[352*320*4], packed=new byte[88*80*4+80*64*4];
    readonly byte[] last=new byte[88*80*4+80*64*4];
    readonly Graphics g;
    readonly BinaryWriter frames;
    public Point Origin;
    public Client(IntPtr h,string path) {
        window=h;
        int[] size=new int[4];
        if(!GetClientRect(h,size)||size[2]!=688||size[3]!=484||!ClientToScreen(h,ref Origin))
            throw new Exception("Expected 688 x 484 Almanac client");
        g=Graphics.FromImage(bitmap);
        frames=new BinaryWriter(File.Open(path,FileMode.CreateNew));
    }
    public void Dispose(){frames.Dispose();g.Dispose();bitmap.Dispose();}
    public double Time(){return Math.Round(clock.Elapsed.TotalMilliseconds,3);}
    public void Check() {
        Point p=new Point();
        if(GetForegroundWindow()!=window || !ClientToScreen(window,ref p) || p!=Origin)
            throw new Exception("Almanac moved or lost foreground");
    }
    public void Move(int x,int y){
        Check();
        if(!SetCursorPos(Origin.X+x,Origin.Y+y))throw new Exception("Cursor failed");
    }
    public void Mouse(bool down) {
        if(down)Check();
        mouse_event(down?2u:4u,0,0,0,UIntPtr.Zero);
    }
    public void Key(byte key,bool down) {
        if(down)Check();
        keybd_event(key,0,down?0u:2u,UIntPtr.Zero);
    }
    public void Capture(double duration) {
        double until=Time()+duration;
        do {
            Check();
            g.CopyFromScreen(new Point(Origin.X+336,Origin.Y),Point.Empty,bitmap.Size);
            double ms=Time();
            var region=bitmap.LockBits(new Rectangle(0,0,352,320),ImageLockMode.ReadOnly,PixelFormat.Format32bppArgb);
            try {Marshal.Copy(region.Scan0,raw,0,raw.Length);}
            finally {bitmap.UnlockBits(region);}
            int i=0;
            for(int y=0;y<320;y+=4)
                for(int x=0;x<352;x+=4){
                    Buffer.BlockCopy(raw,(y*352+x)*4,packed,i,4);
                    i+=4;
                }
            for(int y=0;y<64;y++){
                Buffer.BlockCopy(raw,(y*352+272)*4,packed,i,320);
                i+=320;
            }
            // A bytewise difference keeps repeated static regions small in a ZIP.
            for(int j=0;j<packed.Length;j++){
                byte v=packed[j];
                packed[j]=(byte)(v ^ last[j]);
                last[j]=v;
            }
            frames.Write(ms);frames.Write(packed);
            Thread.Sleep(1);
        }while(Time()<until);
    }
}
'@
$null = [Client]::SetThreadDpiAwarenessContext([IntPtr](-4))
$dir = (New-Item -ItemType Directory -Path $OutputDirectory).FullName
$os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$theme = Get-ItemPropertyValue 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize' -Name AppsUseLightTheme
$env:GLASS_TRACE_FIXTURE = '1'

function Find-Button([string]$name) {
    $client.Check()
    $root = [Windows.Automation.AutomationElement]::FromHandle($handle)
    $condition = [Windows.Automation.PropertyCondition]::new([Windows.Automation.AutomationElement]::NameProperty,$name)
    $nodes = $root.FindAll([Windows.Automation.TreeScope]::Descendants,$condition)
    $matches = @($nodes | Where-Object {$_.Current.ControlType -eq [Windows.Automation.ControlType]::Button})
    if ($matches.Count -gt 1) {throw "Ambiguous button $name"}
    if ($matches.Count) {return $matches[0]}
}

function Get-Invoke([string]$name) {
    $node = Find-Button $name
    if (!$node -or !$node.Current.IsEnabled) {throw "Cannot invoke $name"}
    return $node.GetCurrentPattern([Windows.Automation.InvokePattern]::Pattern)
}

function Record-Step([string]$action, [switch]$State) {
    $event = [ordered]@{action=$action;ms=$client.Time()}
    if ($State) {
        $buttons = [ordered]@{}
        $focus = 'other'
        foreach ($name in 'Calendar help','Session help','Done','Back') {
            $node = Find-Button $name
            if (!$node) {continue}
            $current = $node.Current
            $b = $current.BoundingRectangle
            $buttons[$name] = @(($b.X-$client.Origin.X),($b.Y-$client.Origin.Y),$b.Width,$b.Height)
            if ($current.HasKeyboardFocus) {$focus = $name}
        }
        $event.buttons = $buttons
        $event.focus = $focus
        $event.actions = @(Get-Content $log | Where-Object {$_ -match '^(Calendar help|Session help|Dismiss .*)$'} | ForEach-Object {$_.ToString()})
        Write-Output "$profile $action $focus $($event.actions.Count)"
    }
    $steps.Add($event)
}

function Send-Key([int]$key) {
    $client.Key($key,$true)
    $client.Key($key,$false)
}

function Move-Button([string]$name) {
    $b=(Find-Button $name).Current.BoundingRectangle
    $client.Move(($b.X-$client.Origin.X+$b.Width/2),($b.Y-$client.Origin.Y+$b.Height/2))
    Start-Sleep -Milliseconds 120
}

function Test-Motion {
    Move-Button 'Calendar help'
    $client.Capture(120)
    Record-Step rest -State
    $client.Capture(90)
    Record-Step down
    $client.Mouse($true)
    try {
        $client.Capture(224)
        Record-Step held -State
    } finally {
        Record-Step lift
        $client.Mouse($false)
    }
    $client.Capture(490)
    Record-Step opened -State
    Record-Step escape
    Send-Key 27
    $client.Capture(435)
    Record-Step closed -State

    $client.Mouse($true)
    try {$client.Capture(55)}
    finally {Record-Step early; $client.Mouse($false)}
    $client.Capture(82)
    Record-Step interrupt
    Send-Key 27
    $client.Capture(440)
    Record-Step interrupted -State
    $open = Get-Invoke 'Calendar help'
    Record-Step again
    $open.Invoke()
    $client.Capture(465)
    Record-Step reopened -State
    if ($profile -ne 'reduced') {
        $resume = Get-Invoke 'Calendar help'
        Record-Step leave
        Send-Key 27
        $client.Capture(53)
        Record-Step resume
        $resume.Invoke()
        $client.Capture(445)
        Record-Step resumed -State
    }
    $done = Get-Invoke 'Done'
    Record-Step dismiss
    $done.Invoke()
    $client.Capture(390)
    Record-Step finished -State
}

function Test-Nested {
    Record-Step start -State
    foreach ($step in 'click Calendar help','Escape','click Calendar help','click Session help','Escape down','held Escape','Escape',
                      'invoke Calendar help','invoke Session help','invoke Back','invoke Done',
                      'Space','Tab','Shift-Tab','Space','Tab','Space','Tab','Space') {
        switch -Wildcard ($step) {
            'click *' {
                Move-Button $step.Substring(6)
                $client.Mouse($true)
                try {Start-Sleep -Milliseconds 60} finally {$client.Mouse($false)}
            }
            'invoke *' {(Get-Invoke $step.Substring(7)).Invoke()}
            'Escape' {Send-Key 27}
            'Escape down' {$client.Key(27,$true)}
            'held Escape' {$client.Key(27,$true); $client.Key(27,$false)}
            'Space' {Send-Key 32}
            'Tab' {Send-Key 9}
            'Shift-Tab' {
                $client.Key(16,$true)
                try {Send-Key 9} finally {$client.Key(16,$false)}
            }
        }
        Start-Sleep -Milliseconds 400
        Record-Step $step -State
    }
}

foreach ($profile in 'desktop','touch','reduced','nested-desktop','nested-touch') {
    $log = "$dir\$profile.log"
    $options = '--almanac-study --help-motion'
    if ($profile -like '*touch') {$options += ' --touch'}
    if ($profile -like 'nested-*') {$options += ' --nested-help'}
    if ($profile -eq 'reduced') {$options += ' --reduce-help-motion'}
    $app = Start-Process -PassThru -FilePath $Executable -ArgumentList $options -RedirectStandardOutput $log -RedirectStandardError "$dir\$profile.err"
    try {
        for ($i=0;$i -lt 100;$i++) {
            Start-Sleep -Milliseconds 125
            $app.Refresh()
            if ($app.HasExited) {throw 'No Almanac window'}
            $handle = $app.MainWindowHandle
            if ($handle -ne [IntPtr]::Zero) {break}
        }
        $null = [Client]::SetForegroundWindow($handle)
        Start-Sleep -Milliseconds 1400
        if ([Client]::GetDpiForWindow($handle) -ne 96) {throw 'Expected 96 DPI'}
        $steps = New-Object 'System.Collections.Generic.List[object]'
        $client = [Client]::new($handle,"$dir\$profile.bgra")
        try {
            if ($profile -like 'nested-*') {
                try {Test-Nested} finally {$client.Key(27,$false)}
            } else {Test-Motion}
        } finally {
            $client.Dispose()
            $steps | ConvertTo-Json -Depth 6 | Set-Content -Encoding UTF8 "$dir\$profile.json"
        }
    } finally {
        if (!$app.HasExited) {
            $null = $app.CloseMainWindow()
            if (!$app.WaitForExit(2000)) {$app.Kill()}
        }
        $app.Dispose()
    }
}
[ordered]@{build="$($os.CurrentBuild).$($os.UBR)";dpi=96;arch=$env:PROCESSOR_ARCHITECTURE;
    binary=(Get-FileHash $Executable).Hash;appsUseLightTheme=$theme} |
    ConvertTo-Json | Set-Content -Encoding UTF8 "$dir\host.json"
