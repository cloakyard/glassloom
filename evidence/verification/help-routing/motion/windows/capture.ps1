# Run in a fresh PowerShell process on a foreground test desktop.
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
        if(!GetClientRect(window,size)||size[2]!=688||size[3]!=484||!ClientToScreen(window,ref origin))
            throw new Exception("Invalid Almanac size");
        var rows = new List<int[]>();
        using(var pixels=new Bitmap(1,214))
        using(var g=Graphics.FromImage(pixels)){
            var clock=Stopwatch.StartNew(); bool issued=false;
            do{
              if(GetForegroundWindow()!=window)throw new Exception("Lost foreground");
              g.CopyFromScreen(new Point(origin.X+570,origin.Y+60),Point.Empty,pixels.Size);
              int ms=(int)clock.ElapsedMilliseconds;
              int red=pixels.GetPixel(0,15).R;
              int sum=0;
              for(int y=0;y<214;y++)sum+=pixels.GetPixel(0,y).R;
              if(rows.Count==0){
                if(action=="open"||action=="reverse") Click(origin,670,26);
                if(action=="close")Key(27);
                if(action=="keyboard")Key(32);
                if(action=="outside")Click(origin,288,456);
                clock.Restart();ms=0;
              }
              if(action=="reverse"&&ms>=85&&!issued){Key(27);issued=true;}
              var prev=rows.Count==0?null:rows[rows.Count-1];
              if(prev==null||prev[1]!=red||prev[2]!=sum||(prev[0]<550&&ms>=550))rows.Add(new int[]{ms,red,sum});
              Thread.Sleep(4);
            }while(clock.ElapsedMilliseconds<620);
        }
        return rows.ToArray();
    }
}
'@
$null=New-Item -ItemType Directory $OutputDirectory
$env:GLASS_TRACE_FIXTURE='1'
$app=Start-Process -PassThru -FilePath $Executable -ArgumentList '--almanac-study --help-motion' -RedirectStandardOutput "$OutputDirectory\app.log" -RedirectStandardError "$OutputDirectory\app.err"
try{
    for($i=0;$i -lt 100;$i++){
        Start-Sleep -Milliseconds 125
        $app.Refresh()
        if($app.HasExited){throw 'No Almanac window'}
        $window=$app.MainWindowHandle
        if($window -ne [IntPtr]::Zero){break}
    }
    $null=[Motion]::SetForegroundWindow($window)
    Start-Sleep -Milliseconds 1700
    if([Motion]::GetDpiForWindow($window) -ne 96){throw 'Expected 96 DPI'}
    $result=[ordered]@{}
    foreach($action in 'open','close','keyboard','outside','reverse'){
        $result[$action]=[Motion]::Run($window,$action)
        "Action $action, count $($result[$action].Count)"
    }
    $result|ConvertTo-Json -Depth 5|Set-Content -Encoding UTF8 "$OutputDirectory\steps.json"
}finally{
    if(!$app.HasExited){$null=$app.CloseMainWindow();if(!$app.WaitForExit(2000)){$app.Kill()}}
    $app.Dispose()
}
