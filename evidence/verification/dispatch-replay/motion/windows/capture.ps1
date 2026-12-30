# Disposable interactive Windows desktop at 96 DPI. No desktop screenshots are retained.
param([Parameter(Mandatory=$true)][string]$Executable,
      [Parameter(Mandatory=$true)][string]$OutputDirectory)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
Add-Type -ReferencedAssemblies System.Drawing,System.dll -TypeDefinition @'
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Threading;
public static class Motion {
    [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr h, [Out] int[] rect);
    [DllImport("user32.dll")] static extern bool ClientToScreen(IntPtr h, ref Point p);
    [DllImport("user32.dll")] static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] static extern void mouse_event(uint flags,uint x,uint y,uint n,UIntPtr i);
    [DllImport("user32.dll")] static extern void keybd_event(byte vk,byte scan,uint flags,UIntPtr info);
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr h);
    static void Click(Point p,int x,int y) {
        if(!SetCursorPos(p.X+x,p.Y+y)) throw new Exception("Cursor failed");
        Thread.Sleep(15);
        mouse_event(2,0,0,0,UIntPtr.Zero);Thread.Sleep(25);
        mouse_event(4,0,0,0,UIntPtr.Zero);
    }
    static void Key(byte key) {
        keybd_event(key,0,0,UIntPtr.Zero);keybd_event(key,0,2,UIntPtr.Zero);
    }
    public static int[][] Run(IntPtr window,string action) {
        int[] size=new int[4];var origin=new Point(0,0);
        if(!GetClientRect(window,size)||size[2]!=704||size[3]!=512||!ClientToScreen(window,ref origin))
            throw new Exception("Invalid Dispatch size");
        var rows = new List<int[]>();
        int threshold=482;
        if(action.StartsWith("catch")){threshold=int.Parse(action.Substring(5));action="catch";}
        using (var pixels=new Bitmap(1,512))
        using (var g=Graphics.FromImage(pixels)){
            var clock=Stopwatch.StartNew();bool held=false;int caught=-1;
            try {
              do {
                if(GetForegroundWindow()!=window) throw new Exception("Lost foreground");
                g.CopyFromScreen(new Point(origin.X+352,origin.Y),Point.Empty,pixels.Size);
                int ms=(int)clock.ElapsedMilliseconds;
                int lo=-1,hi=-1;
                for(int y=48;y<512;y++){
                  Color c=pixels.GetPixel(0,y);
                  if(Math.Abs(c.R-24)<=24&&Math.Abs(c.G-126)<=24&&Math.Abs(c.B-250)<=24){
                    if(lo<0)lo=y;hi=y;
                  }
                }
                int center=(lo>=0&&hi-lo>=2&&hi-lo<=5)?(hi+lo+1)/2:-1;
                if(rows.Count==0){
                   if(action=="open"||action=="catch"||action=="reverse") Click(origin,310,153);
                   if(action=="close")Key(27);
                   if(action=="minimum")Key(36);
                   if(action=="maximum"||action=="stationary")Key(35);
                   clock.Restart();ms=0;
                } else if(action=="stationary" && center>125 && center<180 && caught<0){
                   // Aim inside the upper half of the moving 28 pt hit area.
                   if(!SetCursorPos(origin.X+352,origin.Y+center-8)) throw new Exception("Cursor failed");
                   mouse_event(2,0,0,0,UIntPtr.Zero);held=true;caught=ms;
                } else if((action=="catch"||action=="reverse") && center>350 && center<=threshold && caught<0){
                   if(action=="catch"){
                      if(!SetCursorPos(origin.X+352,origin.Y+center)) throw new Exception("Cursor failed");
                      mouse_event(2,0,0,0,UIntPtr.Zero); held=true;
                   }else{Key(27);}
                   caught=ms;
                }
                if(action=="catch"&&held&&ms>=caught+340&&ms<caught+480)SetCursorPos(origin.X+352,origin.Y+245);
                if(held&&ms>=caught+480){mouse_event(4,0,0,0,UIntPtr.Zero);held=false;}
                int bg=pixels.GetPixel(0,10).R;
                var last=rows.Count==0?null:rows[rows.Count-1];
                if(last==null||last[1]!=center||last[2]!=bg||last[3]!=caught||
                     (last[0]<320&&ms>=320)||(caught>=0&&last[0]<caught+315&&ms>=caught+315)||(caught>=0&&last[0]<caught+460&&ms>=caught+460)||(last[0]<650&&ms>=650)||(last[0]<950&&ms>=950))
                   rows.Add(new int[]{ms,center,bg,caught});
                Thread.Sleep(3);
              } while(clock.ElapsedMilliseconds<1000);
            } finally {if(held)mouse_event(4,0,0,0,UIntPtr.Zero);}
        }
        return rows.ToArray();
    }
}
'@
$null=New-Item -ItemType Directory $OutputDirectory
$env:GLASS_TRACE_FIXTURE='1'
$app=Start-Process -PassThru -FilePath $Executable -ArgumentList '--dispatch-study' -RedirectStandardOutput "$OutputDirectory\app.log" -RedirectStandardError "$OutputDirectory\app.err"
try{
    for($i=0;$i -lt 100;$i++){
        Start-Sleep -Milliseconds 125
        $app.Refresh()
        if($app.HasExited){throw 'No Dispatch window'}
        $window=$app.MainWindowHandle
        if($window -ne [IntPtr]::Zero){break}
    }
    $null=[Motion]::SetForegroundWindow($window)
    Start-Sleep -Milliseconds 1700
    if([Motion]::GetDpiForWindow($window) -ne 96){throw 'Expected 96 DPI'}
    $result=[ordered]@{}
    foreach($action in 'open','maximum','minimum','stationary','close','catch390','close390','catch375','close375','reverse'){
        $mode=if ($action -like 'close*') {'close'} else {$action}
        $result[$action]=[Motion]::Run($window,$mode)
        "Action $action, count $($result[$action].Count)"
    }
    $os=Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
    [ordered]@{build="$($os.CurrentBuild).$($os.UBR)";dpi=96;sha256=(Get-FileHash $Executable).Hash;steps=$result} |
        ConvertTo-Json -Depth 6 -Compress | Set-Content -Encoding UTF8 "$OutputDirectory\steps.json"
}finally{
    if(!$app.HasExited){$null=$app.CloseMainWindow();if(!$app.WaitForExit(2000)){$app.Kill()}}
    $app.Dispose()
}
