# Called from status-windows.ps1 with the current Lightbox registration.
Add-Type -AssemblyName System.Drawing
Add-Type -ReferencedAssemblies System.Drawing,System.dll -TypeDefinition @'
using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Threading;
public sealed class StatusProbe : IDisposable {
    // ARM64 NOTIFYICONDATAW. NIM_DELETE only needs the prefix through uID.
    [StructLayout(LayoutKind.Sequential,Size=976)]
    private struct IconData {public uint size;public IntPtr owner;public uint id;}
    [DllImport("shell32.dll",CharSet=CharSet.Unicode)] static extern bool Shell_NotifyIconW(uint op,ref IconData data);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern uint RegisterWindowMessageW(string s);
    [DllImport("user32.dll")] static extern bool PostMessageW(IntPtr h,uint msg,IntPtr w,IntPtr l);
    [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
    [DllImport("user32.dll")] public static extern bool ShowWindowAsync(IntPtr h,int action);
    [DllImport("user32.dll")] static extern IntPtr WindowFromPoint(Point p);
    [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr h,uint flags);
    [DllImport("user32.dll")] static extern void keybd_event(byte key,byte scan,uint flags,UIntPtr info);
    readonly IntPtr owner;
    readonly Point origin;
    readonly Stopwatch clock=Stopwatch.StartNew();
    readonly Bitmap bitmap=new Bitmap(336,200);
    readonly byte[] raw=new byte[336*200*4], data=new byte[84*50*4], last=new byte[84*50*4];
    readonly Graphics g;
    readonly BinaryWriter file;
    public StatusProbe(IntPtr handle,int x,int y,string directory){
        owner=handle;
        origin=new Point(x,y);
        g=Graphics.FromImage(bitmap);
        file=new BinaryWriter(File.Open(Path.Combine(directory,"motion.bin"),FileMode.CreateNew));
    }
    public void Dispose(){file.Dispose();g.Dispose();bitmap.Dispose();}
    public void DropIcon(){
        IconData icon=new IconData{size=(uint)Marshal.SizeOf(typeof(IconData)),owner=owner,id=0x474c0001};
        if(!Shell_NotifyIconW(2,ref icon))throw new Exception("Could not delete the Lightbox icon");
    }
    public void Recreate(){
        uint msg=RegisterWindowMessageW("TaskbarCreated");
        if(msg==0||!PostMessageW(owner,msg,IntPtr.Zero,IntPtr.Zero))throw new Exception("Could not notify Lightbox");
    }
    public void Key(byte key){
        keybd_event(key,0,0,UIntPtr.Zero);
        keybd_event(key,0,2,UIntPtr.Zero);
    }
    public double Time(){return Math.Round(clock.Elapsed.TotalMilliseconds,3);}
    void Check(int x,int y){
        if(GetAncestor(WindowFromPoint(new Point(origin.X+x,origin.Y+y)),2)!=owner)
            throw new Exception("Obstructed Lightbox region "+x+" "+y);
    }
    public void Capture(int ms,string snapshot){
        double end=Time()+ms;
        do{
            Check(0,0);Check(0,199);Check(335,0);Check(335,199);Check(168,100);
            g.CopyFromScreen(origin,Point.Empty,bitmap.Size);
            double t=Time();
            var region=bitmap.LockBits(new Rectangle(0,0,336,200),ImageLockMode.ReadOnly,PixelFormat.Format32bppArgb);
            try{Marshal.Copy(region.Scan0,raw,0,raw.Length);}
            finally{bitmap.UnlockBits(region);}
            int i=0;
            for(int y=0;y<200;y+=4)
                for(int x=0;x<336;x+=4){
                    Buffer.BlockCopy(raw,(336*y+x)*4,data,i,4);
                    i+=4;
                }
            for(i=0;i<data.Length;i++){
                byte v=data[i];
                data[i]=(byte)(v^last[i]);
                last[i]=v;
            }
            file.Write(t);file.Write(data);
            Thread.Sleep(1);
        }while(Time()<end);
        if(snapshot.Length>0)File.WriteAllBytes(snapshot,raw);
    }
}
'@
if ($dpi -ne 96 -or $env:PROCESSOR_ARCHITECTURE -ne 'ARM64') {throw 'Expected Windows ARM64 at 96 DPI'}
$anchor = @(Named (Owner) 'Capture')[0].Current.BoundingRectangle
$left = [int]$anchor.X - 172
$top = [int]($anchor.Y + $anchor.Height/2) + 6
$probe = [StatusProbe]::new($handle,$left,$top,$dir)
$steps = New-Object 'System.Collections.Generic.List[object]'

function Mark([string]$event) {
    $steps.Add([ordered]@{step=$event;ms=$probe.Time()})
}
function State([string]$event, [switch]$Image) {
    $root = Owner
    $controls = [ordered]@{}
    foreach($name in 'Capture','Take Photo','Scan Document','Add Sketch','Next device','Done') {
        $nodes = @(Named $root $name)
        if ($nodes.Count -gt 1) {throw "Duplicate $name"}
        if ($nodes.Count) {
            $v=$nodes[0].Current
            $b=$v.BoundingRectangle
            $controls[$name]=@($v.ControlType.ProgrammaticName,$v.IsEnabled,$v.HasKeyboardFocus,
                ($b.X-$left),($b.Y-$top),$b.Width,$b.Height)
        }
    }
    if ($Image) {$probe.Capture(0,"$dir\$event.bgra")}
    $steps.Add([ordered]@{step=$event;ms=$probe.Time();controls=$controls})
    Write-Output "$event $($controls.Keys)"
}
function Tray-Press([string]$tag,[int]$hold,[switch]$Right) {
    $target = Icon
    $box = $target.Current.BoundingRectangle
    $x = [int]($box.X+$box.Width/2)
    $y = [int]($box.Y+$box.Height/2)
    if (!$target.Current.IsEnabled -or ![TrayInput]::SetCursorPos($x,$y)) {throw 'Invalid tray target'}
    Start-Sleep -Milliseconds 160
    if ($target.Current.Name -cne 'Capture' -or $target.Current.IsOffscreen -or
        ![TrayInput]::OwnsPoint($handle,$x,$y)) {throw 'Tray owner changed'}
    $probe.Capture(75,'')
    $down=if($Right){8}else{2}
    Mark "$tag-down"
    [TrayInput]::mouse_event($down,0,0,0,[UIntPtr]::Zero)
    try {$probe.Capture($hold,'')}
    finally {
        Mark "$tag-up"
        [TrayInput]::mouse_event(($down*2),0,0,0,[UIntPtr]::Zero)
    }
    $probe.Capture(580,'')
    State "$tag-open" -Image
}
function Measure-Key([string]$tag,[byte]$key,[switch]$Image) {
    $null=Owner
    Mark "$tag-key"
    $probe.Key($key)
    $probe.Capture(465,'')
    State $tag -Image:$Image
}
function Row-Target([string]$name) {
    $row=@(Named (Owner) $name)
    if ($row.Count -ne 1) {throw "No unique row $name"}
    $b=$row[0].Current.BoundingRectangle
    if (![TrayInput]::SetCursorPos(($b.X+$b.Width/2),($b.Y+$b.Height/2))) {throw 'Cursor failed'}
    Start-Sleep -Milliseconds 280
    $null=Owner
}
try {
    $probe.Capture(160,'')
    State 'rest' -Image
    Tray-Press 'menu' 325
    Measure-Key 'skip' 40 -Image
    Measure-Key 'escape' 27 -Image
    Tray-Press 'menu-right' 55 -Right
    Row-Target 'Scan Document'
    State 'hover' -Image
    Row-Target 'Add Sketch'
    State 'disabled' -Image
    Measure-Key 'dismiss' 27
    Send-Key 'v'
    $probe.Capture(125,'')
    State 'panel-rest' -Image
    Tray-Press 'panel' 325
    Measure-Key 'panel-escape' 27
    Tray-Press 'panel-right' 55 -Right
    Measure-Key 'panel-dismiss' 27
    Send-Key 'v'

    # A later in-window shortcut must keep its own point-menu reveal.
    $probe.Capture(125,'')
    Measure-Key 'shortcut' 65 -Image
    Measure-Key 'shortcut-escape' 27

    # Touch only the fixture's own registration. Never exit Explorer or broadcast.
    $null=Icon
    if (![TrayInput]::Registered($handle)) {throw 'No test icon'}
    $probe.DropIcon()
    Start-Sleep -Milliseconds 480
    if ([TrayInput]::Registered($handle)) {throw 'Registration remained'}
    Mark 'unregistered'
    $probe.Recreate()
    Start-Sleep -Milliseconds 600
    $null=Icon
    if (![TrayInput]::Registered($handle)) {throw 'Missing replacement registration'}
    Mark 'reregistered'
    Click (Icon)
    State 'replacement'
    # Explorer owns the tray gesture. Exercise a drag on the resulting menu.
    Row-Target 'Scan Document'
    [TrayInput]::mouse_event(2,0,0,0,[UIntPtr]::Zero)
    try {
        Row-Target 'Add Sketch'
        State 'miss-armed' -Image
    } finally {[TrayInput]::mouse_event(4,0,0,0,[UIntPtr]::Zero)}
    Start-Sleep -Milliseconds 350
    State 'miss-released'
    Row-Target 'Scan Document'
    [TrayInput]::mouse_event(2,0,0,0,[UIntPtr]::Zero)
    try {
        Row-Target 'Take Photo'
        Row-Target 'Scan Document'
        State 'dragged' -Image
    } finally {[TrayInput]::mouse_event(4,0,0,0,[UIntPtr]::Zero)}
    Start-Sleep -Milliseconds 420
    State 'dropped'
    $null=[StatusProbe]::ShowWindowAsync($handle,6)
    Start-Sleep -Milliseconds 725
    if (![StatusProbe]::IsIconic($handle)) {throw 'Owner not minimized'}
    Mark 'minimized'
    Click (Icon) $true
    if ([StatusProbe]::IsIconic($handle)) {throw 'Owner still minimized'}
    State 'restored' -Image
    Send-Key '{DOWN}'
    State 'restore-skip'
    Send-Key '{ENTER}'
    State 'imported'
    if (!$app.CloseMainWindow() -or !$app.WaitForExit(6000)) {throw 'Close failed'}
    Start-Sleep -Milliseconds 600
    if ([TrayInput]::Registered($handle)) {throw 'Icon survived close'}
    Mark 'removed'
} finally {
    $probe.Dispose()
    [ordered]@{build="$($os.CurrentBuild).$($os.UBR)";dpi=$dpi;arch=$env:PROCESSOR_ARCHITECTURE;
        binary=(Get-FileHash $exe).Hash;steps=$steps} |
        ConvertTo-Json -Depth 8 | Set-Content -Encoding UTF8 "$dir\run.json"
}
