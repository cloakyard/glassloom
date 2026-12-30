# Windows 11 ARM64, English desktop at 96 DPI. Keep the test desktop free of other input.
param([Parameter(Mandatory=$true)][string]$Examples,
      [Parameter(Mandatory=$true)][string]$OutputDirectory,
      [ValidateSet('before','cow','current','opaque','rtl','bright')][string[]]$Cases=@('current','cow','opaque','rtl','bright'))
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes,System.Windows.Forms,System.Drawing,WindowsBase
Add-Type -ReferencedAssemblies System.Drawing,System.dll -TypeDefinition @'
using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
public static class TreeProbe {
    [StructLayout(LayoutKind.Sequential)]
    struct Rect {public int Left, Top, Right, Bottom;}
    [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr h,out Rect r);
    [DllImport("user32.dll")] static extern bool ClientToScreen(IntPtr h,ref Point p);
    [DllImport("user32.dll")] static extern IntPtr WindowFromPoint(Point p);
    [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr h,uint flags);
    [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr dpi);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x,int y);
    [DllImport("user32.dll")] static extern void mouse_event(uint flags,uint dx,uint dy,uint data,UIntPtr info);
    public static Rectangle Bounds(IntPtr handle){
        Point p=Point.Empty;
        Rect r;
        if(!GetClientRect(handle,out r)||!ClientToScreen(handle,ref p))
            throw new Exception("Missing app bounds");
        return new Rectangle(p.X,p.Y,r.Right,r.Bottom);
    }
    public static void Click(IntPtr handle, int x,int y){
        if(!SetCursorPos(x,y))throw new Exception("Could not move pointer");
        System.Threading.Thread.Sleep(80);
        if(GetForegroundWindow()!=handle||GetAncestor(WindowFromPoint(new Point(x,y)),2)!=handle)
            throw new Exception("Trigger obscured");
        mouse_event(2,0,0,0,UIntPtr.Zero);
        mouse_event(4,0,0,0,UIntPtr.Zero);
    }
    [DllImport("user32.dll")] static extern void keybd_event(byte key, byte scan, uint flags, UIntPtr info);
    // Start at Down on Depth contours. The command skips disabled Currents.
    // Keep a small grid of the adjacent panel as it previews Style.
    public static void Preview(IntPtr h,Rectangle area,int x,int y,string path){
        var origin = new Point(area.Left+x,area.Top+y);
        var end = new Point(origin.X+79,origin.Y+75);
        if(!area.Contains(origin)||!area.Contains(end))throw new Exception("Preview outside owner");
        using(var stream = new System.IO.BinaryWriter(System.IO.File.Create(path)))
        using(var bmp = new Bitmap(80,76,PixelFormat.Format24bppRgb))
        using(var graphics = Graphics.FromImage(bmp)){
            if(GetForegroundWindow()!=h)throw new Exception("Owner changed");
            graphics.CopyFromScreen(origin,Point.Empty,bmp.Size);
            stream.Write(x);stream.Write(y);
            var clock=System.Diagnostics.Stopwatch.StartNew();
            keybd_event(40,0,0,UIntPtr.Zero);
            keybd_event(40,0,2,UIntPtr.Zero);
            while(clock.ElapsedMilliseconds<825){
                if(GetForegroundWindow()!=h || GetAncestor(WindowFromPoint(origin),2)!=h ||
                    GetAncestor(WindowFromPoint(end),2)!=h)throw new Exception("Preview obscured");
                graphics.CopyFromScreen(origin,Point.Empty,bmp.Size);
                stream.Write(clock.Elapsed.TotalMilliseconds);
                for(int row=0;row<76;row+=4)for(int col=0;col<80;col+=4){
                    Color c=bmp.GetPixel(col,row);
                    stream.Write(c.R);stream.Write(c.G);stream.Write(c.B);
                }
                System.Threading.Thread.Sleep(6);
            }
        }
    }
    public static void Capture(IntPtr h,Rectangle area,string path){
        if(GetForegroundWindow()!=h || Bounds(h)!=area)throw new Exception("Owner changed");
        for(int i=0;i<3;i++)for(int j=0;j<3;j++)
            if(GetAncestor(WindowFromPoint(new Point(area.Left+8+i*(area.Width-17)/2,area.Top+8+j*(area.Height-17)/2)),2)!=h)
                throw new Exception("Owner covered");
        using(var bmp=new Bitmap(area.Width,area.Height,PixelFormat.Format24bppRgb)){
            using(var g=Graphics.FromImage(bmp))g.CopyFromScreen(area.Location,Point.Empty,area.Size);
            bmp.Save(path,ImageFormat.Png);
        }
    }
}
'@
$null=[TreeProbe]::SetThreadDpiAwarenessContext([IntPtr](-4))
$base=(New-Item -ItemType Directory -Path $OutputDirectory).FullName
$os=Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
$env:GLASS_TRACE_FIXTURE='1'
function Owner {
    if ($app.HasExited -or [TreeProbe]::GetForegroundWindow() -ne $handle) {throw 'Glass menu needs focus'}
    [Windows.Automation.AutomationElement]::FromHandle($handle)
}
function Trigger {
    $button=@((Owner).FindAll([Windows.Automation.TreeScope]::Descendants,[Windows.Automation.Condition]::TrueCondition) |
        Where-Object { $_.Current.Name -eq 'Layers' -and $_.Current.ControlType -eq [Windows.Automation.ControlType]::Button })
    if ($button.Count -ne 1) {throw 'Missing Layers button'}
    $button[0]
}
function Open-Tree {
    $b=(Trigger).Current.BoundingRectangle
    [TreeProbe]::Click($handle,($b.X+$b.Width/2),($b.Y+$b.Height/2))
}
function Save-Stage([string]$name,[string]$key='',[int]$delay=370) {
    if ($key) {
        $null=Owner
        [System.Windows.Forms.SendKeys]::SendWait($key)
    }
    Start-Sleep -Milliseconds $delay
    $controls=[ordered]@{}
    foreach($node in (Owner).FindAll([Windows.Automation.TreeScope]::Descendants,[Windows.Automation.Condition]::TrueCondition)) {
        $v=$node.Current
        $b=$v.BoundingRectangle
        $id=$v.ControlType.ProgrammaticName.Substring(12)+'/'+$v.Name
        if ($controls.Contains($id)) {throw "Duplicate $id"}
        $controls[$id]=@($v.IsEnabled,$v.HasKeyboardFocus,($b.X-$area.Left),($b.Y-$area.Top),$b.Width,$b.Height)
    }
    [TreeProbe]::Capture($handle,$area,"$dir\$name.png")
    $stages[$name]=$controls
    "$name $($controls.Count)"
}
foreach($case in $Cases) {
    $dir=(New-Item -ItemType Directory -Path "$base\$case").FullName
    $mirror=$case -in @('rtl','bright')
    $env:GLASS_MENU_TREE=if ($mirror) {'left'} else {'right'}
    $env:TEST_LIGHT=if ($case -eq 'bright') {'1'} else {$null}
    $name=if ($case -in @('before','cow')) {$case} elseif ($mirror) {'mirror'} else {'menu'}
    $exe=Join-Path $Examples "$name.exe"
    $arguments=if ($case -eq 'opaque') {'--study --opaque'} else {'--study'}
    $app=Start-Process $exe -ArgumentList $arguments -PassThru -RedirectStandardError "$dir\app.err" -RedirectStandardOutput "$dir\actions.txt"
    try {
        for ($i=0;$i -lt 80;$i++) {
            Start-Sleep -Milliseconds 150
            $app.Refresh()
            $handle=$app.MainWindowHandle
            if (($handle -and $app.MainWindowTitle -eq 'Glass menu') -or $app.HasExited) {break}
        }
        if (!$handle) {throw 'Missing menu window'}
        $null=[TreeProbe]::SetForegroundWindow($handle)
        Start-Sleep -Milliseconds 780
        $dpi=[TreeProbe]::GetDpiForWindow($handle)
        if ($dpi -ne 96 -or $env:PROCESSOR_ARCHITECTURE -ne 'ARM64') {throw "Expected ARM64 at 96 DPI, got $env:PROCESSOR_ARCHITECTURE, $dpi, $($app.MainWindowTitle)"}
        $area=[TreeProbe]::Bounds($handle)
        $null=[TreeProbe]::SetCursorPos(($area.Left+24),($area.Top+24))
        $stages=[ordered]@{}
        $forward=if ($mirror) {'{LEFT}'} else {'{RIGHT}'}
        $back=if ($mirror) {'{RIGHT}'} else {'{LEFT}'}
        (Trigger).SetFocus()
        Save-Stage 'rest'
        Open-Tree
        Save-Stage 'opened'
        Save-Stage 'first' '{DOWN}'
        $row=$stages['first']['MenuItem/Style']
        $x=if ($mirror) {$row[2]-92} else {$row[2]+$row[4]+12}
        [TreeProbe]::Preview($handle,$area,$x,($row[3]+3),"$dir\preview.bin")
        Save-Stage 'style' '' 95
        Save-Stage 'child' $forward 535
        Save-Stage 'weight' '{DOWN}' 785
        Save-Stage 'grandchild' $forward 535
        Save-Stage 'back' $back
        Save-Stage 'again' $forward 535
        Save-Stage 'skip' '{DOWN}'
        Save-Stage 'chosen' '{ENTER}' 660
        Open-Tree
        Save-Stage 'reopen'
        Save-Stage 'prefix' 'so'
        Save-Stage 'cancel' '{ESC}'
        $holds=[ordered]@{}
        if ($case -in @('current','cow')) {
            # Reuse prior frames to avoid querying UIA during the handoff.
            $rootRow=$stages['first']['MenuItem/Style']
            $childRow=$stages['child']['MenuItem/Weight']
            $sx=$area.Left+$rootRow[2]+$rootRow[4]/2
            $sy=$area.Top+$rootRow[3]+$rootRow[5]/2
            $wx=$area.Left+$childRow[2]+$childRow[4]/2
            $wy=$area.Top+$childRow[3]+$childRow[5]/2
            foreach($ms in 75,150,470) {
                Open-Tree
                Start-Sleep -Milliseconds 390
                $null=Owner
                $held=[Diagnostics.Stopwatch]::StartNew()
                if (![TreeProbe]::SetCursorPos($sx,$sy)) {throw 'Missing Style'}
                Start-Sleep -Milliseconds $ms
                if (![TreeProbe]::SetCursorPos($wx,$wy)) {throw 'Missing Weight'}
                $holds["hover-$ms"]=[math]::Round($held.Elapsed.TotalMilliseconds,2)
                Save-Stage "hover-$ms" '' 1060
                [TreeProbe]::Click($handle,($area.Left+18),($area.Top+300))
                Start-Sleep -Milliseconds 350
            }
        }
        [ordered]@{holds=$holds;build="$($os.CurrentBuild).$($os.UBR)";arch=$env:PROCESSOR_ARCHITECTURE;dpi=$dpi;
            size=@($area.Width,$area.Height);binary=(Get-FileHash $exe).Hash;case=$case;stages=$stages} |
            ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 "$dir\run.json"
    } finally {
        if (!$app.HasExited) { $null=$app.CloseMainWindow(); if (!$app.WaitForExit(3000)) {$app.Kill()} }
    }
}
