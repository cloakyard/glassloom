# Drive only the foreground example window on a disposable Windows desktop at 96 dpi.
param([Parameter(Mandatory=$true)][string]$Executable,
      [Parameter(Mandatory=$true)][string]$Plan,
      [Parameter(Mandatory=$true)][string]$OutputDirectory,
      [string]$SidebarDescriptions)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes,System.Windows.Forms,System.Drawing
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class StudyWindow {
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr h);
    [DllImport("user32.dll")] public static extern bool ShowWindowAsync(IntPtr h, int command);
    [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint msg, IntPtr w, IntPtr l);
    [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h, [Out] int[] rectangle);
    [DllImport("user32.dll")] public static extern bool ClientToScreen(IntPtr h, ref long p);
    [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr dpi);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern void mouse_event(uint flags, uint dx, uint dy, uint buttons, UIntPtr info);
}
'@
$null = [StudyWindow]::SetThreadDpiAwarenessContext([IntPtr](-4))
$null = New-Item -ItemType Directory -Path $OutputDirectory
$os = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion'
function Confirm-Focus {
    if ([StudyWindow]::GetForegroundWindow() -ne $handle) {throw 'Example lost focus'}
}
function Move-Pointer([int]$X,[int]$Y) {
    Confirm-Focus
    if (![StudyWindow]::SetCursorPos(($left+$X),($top+$Y))) {throw 'Cursor failed'}
}
function Press-Button([uint32]$Flags) {
    [StudyWindow]::mouse_event($Flags,0,0,0,[UIntPtr]::Zero)
}
$env:GLASS_TRACE_FIXTURE = '1'
[ordered]@{os="Windows 11";build="$($os.CurrentBuild).$($os.UBR)";dpi=96;input='SendKeys, UI Automation and pointer'} |
    ConvertTo-Json | Set-Content -Encoding UTF8 (Join-Path $OutputDirectory 'host.json')

function Get-Peers {
    $root = [Windows.Automation.AutomationElement]::FromHandle($handle)
    $root.FindAll([Windows.Automation.TreeScope]::Descendants,[Windows.Automation.Condition]::TrueCondition)
}

function Read-Peers {
    if ($case.sidebar) {
        # FullDescription is unavailable in the managed UIA client.
        $descriptions = @{}
        foreach ($line in (& $SidebarDescriptions $handle.ToInt64())) {
            $label,$text=$line -split '=',2
            $descriptions[$label]=$text
        }
        if ($LASTEXITCODE) {throw 'Cannot read sidebar descriptions'}
    }
    foreach ($node in Get-Peers) {
        $item = $node.Current
        $role = $item.ControlType.ProgrammaticName -replace '^ControlType\.', ''
        $range = ($case.inspector -or $case.daybreak -or $case.almanac -or $case.folio -or $case.dispatch -or $extended) -and $role -in @('Slider','Separator','CheckBox','ProgressBar','Image')
        $studyPeer = $extended -and $role -in @('Tab','TabItem','Document','DataGrid','DataItem','Header','HeaderItem','Table','Tree','TreeItem','List','Custom')
        $surface = ($case.dispatch -or $extended) -and $role -in @('Window','Pane','Group')
        if (!$range -and !$studyPeer -and !$surface -and !($case.sidebar -and $role -in @('Tree','TreeItem')) -and !($case.palette -and $role -in @('Slider','Window','Group','Pane')) -and $role -notin @('Edit','Text','Button','RadioButton','ListItem','Menu','MenuItem','SplitButton','ToolBar')) {continue}
        $box=$item.BoundingRectangle
        if ($box.IsEmpty) {continue}
        $record=[ordered]@{role=$role;name=$item.Name;focused=$item.HasKeyboardFocus;enabled=$item.IsEnabled;
            selected=$false;bounds=@(($box.X-$left),($box.Y-$top),$box.Width,$box.Height)}
        if ($case.toolbar -and $role -eq 'Button') {
            $parent=[Windows.Automation.TreeWalker]::RawViewWalker.GetParent($node)
            $record.parent=$parent.Current.ControlType.ProgrammaticName -replace '^ControlType\.', ''
        }
        $pattern=$null
        if ($node.TryGetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern,[ref]$pattern)) {
            $record.selected=$pattern.Current.IsSelected
        } elseif (($case.folio -or $case.almanac -or $case.dispatch -or $extended) -and
                  $node.TryGetCurrentPattern([Windows.Automation.TogglePattern]::Pattern,[ref]$pattern)) {
            $record.selected=$pattern.Current.ToggleState -eq [Windows.Automation.ToggleState]::On
        }
        if ($case.table) {
            $record.expanded=$null
            if ($node.TryGetCurrentPattern([Windows.Automation.ExpandCollapsePattern]::Pattern,[ref]$pattern)) {
                $record.expanded=$pattern.Current.ExpandCollapseState -eq 'Expanded'
            }
        }
        if ($case.sidebar) {
            $record.description=$item.HelpText
            $record.expanded=$null
            if ($role -eq 'TreeItem') {
                if (!$descriptions.ContainsKey($item.Name)) {throw "No native row for $($item.Name)"}
                $record.description=$descriptions[$item.Name]
            }
            if ($node.TryGetCurrentPattern([Windows.Automation.ExpandCollapsePattern]::Pattern,[ref]$pattern)) {
                $record.expanded=$pattern.Current.ExpandCollapseState -eq 'Expanded'
            }
        }
        if ($range -and $node.TryGetCurrentPattern([Windows.Automation.RangeValuePattern]::Pattern,[ref]$pattern)) {
            $record.value=$pattern.Current.Value
        } elseif ($role -eq 'Slider') {
            $record.value=$node.GetCurrentPattern([Windows.Automation.RangeValuePattern]::Pattern).Current.Value
        }
        if ($role -eq 'Edit' -or ($extended -and $role -eq 'Document')) {
            if ($node.TryGetCurrentPattern([Windows.Automation.ValuePattern]::Pattern,[ref]$pattern)) {
                $record.value=$pattern.Current.Value
            } elseif ($node.TryGetCurrentPattern([Windows.Automation.TextPattern]::Pattern,[ref]$pattern)) {
                $record.value=$pattern.DocumentRange.GetText(-1)
            }
        }
        $record
    }
}

function Click-Point([int]$X,[int]$Y) {
    Move-Pointer $X $Y
    Press-Button 2
    try {Start-Sleep -Milliseconds 44} finally {Press-Button 4}
}

$keys=@{down='{DOWN}';up='{UP}';escape='{ESC}';enter='{ENTER}';Tab='{TAB}';space=' ';backspace='{BACKSPACE}';
        'ctrl-Page_Down'='^{PGDN}';'ctrl-Page_Up'='^{PGUP}';F2='{F2}';F3='{F3}';F4='{F4}';F5='{F5}';F6='{F6}';
        pageup='{PGUP}';pagedown='{PGDN}';home='{HOME}';end='{END}';'ctrl-p'='^p';'ctrl-shift-p'='^+p';'ctrl-shift-k'='^+k';'ctrl-shift-s'='^+s';
        left='{LEFT}';right='{RIGHT}';'ctrl-z'='^z';'shift-Tab'='+{TAB}';delete='{DEL}';
        'ctrl-shift-i'='^+i';'ctrl-shift-t'='^+t';'ctrl-1'='^1';'ctrl-2'='^2';'ctrl-n'='^n';'ctrl-l'='^l';'ctrl-w'='^w';'ctrl-s'='^s';
        'ctrl-r'='^r';'ctrl-d'='^d';'ctrl-t'='^t';'ctrl-k'='^k';'ctrl-a'='^a';'ctrl-b'='^b';'ctrl-c'='^c';'ctrl-i'='^i';'ctrl-u'='^u';'ctrl-v'='^v';'ctrl-x'='^x';
        'ctrl-y'='^y';'ctrl-home'='^{HOME}';'ctrl-end'='^{END}';'ctrl-shift-z'='^+z';
        'shift-home'='+{HOME}';'shift-end'='+{END}';'shift-left'='+{LEFT}';'shift-down'='+{DOWN}';
        'shift-right'='+{RIGHT}';'shift-up'='+{UP}'}
foreach ($case in (Get-Content -Encoding UTF8 -Raw $Plan | ConvertFrom-Json)) {
    $mode = $case.mode
    $folder = Join-Path $OutputDirectory $mode
    $null = New-Item -ItemType Directory -Path $folder
    $launch = @{FilePath=$Executable;PassThru=$true;RedirectStandardOutput=(Join-Path $folder 'app.log');
                RedirectStandardError=(Join-Path $folder 'app.err')}
    if ($mode -eq 'water') {$launch.ArgumentList = '--water'}
    if ($case.toolbar) {$launch.ArgumentList = '--overflow-study ' + ($case.toolbar -join ' ')}
    if ($case.palette) {$launch.ArgumentList = '--palette-study'}
    if ($case.sidebar) {
        if (!$SidebarDescriptions) {throw 'Specify -SidebarDescriptions for native UIA reads'}
        $launch.ArgumentList = "--sidebar-study --height=$($case.height)"
    }
    if ($case.daybreak) {
        $launch.ArgumentList = '--daybreak-study'
        if ($mode -eq 'elastic') {$launch.ArgumentList += ' --elastic'}
    }
    $extended = $case.shapes -or $case.postcard -or $case.material -or $case.desk -or $case.studio -or $case.quill -or $case.atlas -or $case.table
    foreach ($study in 'almanac','dispatch','folio','quill','atlas','table','studio','shapes','material') {
        if ($case.$study) {$launch.ArgumentList = "--$study-study"}
    }
    if ($case.shapes -and $case.mode -eq 'inherited') {$launch.ArgumentList = '--inherited-study'}
    if ($case.shapes -and $case.mode -eq 'strokes') {$launch.ArgumentList = '--stroke-study'}
    if ($case.inspector) {$launch.ArgumentList = '--inspector-study'}
    if ($case.drawing) {$launch.ArgumentList = '--drawing-study'}
    if ($case.contours) {$launch.ArgumentList = '--study --guest'}
    if ($case.desk) {
        $layout = Join-Path $OutputDirectory 'toolbar.json'
        $launch.ArgumentList = "--desk-study $($case.width) --layout `"$layout`""
    }
    if ($case.commands) {$launch.ArgumentList = '--command-study'}
    if ($case.form) {$launch.ArgumentList = "--form-study $mode " + $case.form}
    if ($case.text) {
        $labels = Join-Path $folder 'labels.json'
        [IO.File]::WriteAllText($labels,($case.text | ConvertTo-Json),[Text.UTF8Encoding]::new($false))
        $launch.ArgumentList = '--recovery "' + $labels + '" ' + $case.width
        if ($case.height -eq 142) {$launch.ArgumentList += ' --large'}
    }
    $trace = $case.commands -or $case.palette -or $case.sidebar -or $case.drawing -or $case.daybreak -or $case.inspector -or
             $case.almanac -or $case.dispatch -or $case.folio -or $extended
    $priorDirectory=$env:GLASS_FOLIO_DIR
    $priorReport=$env:GLASS_POSTCARD_REPORT
    try {
        if ($case.folio) {$env:GLASS_FOLIO_DIR=Join-Path $folder 'files'}
        if ($case.postcard) {$env:GLASS_POSTCARD_REPORT=Join-Path $folder 'actions.tsv'}
        $app=Start-Process @launch
    } finally {
        if ($case.folio) {$env:GLASS_FOLIO_DIR=$priorDirectory}
        if ($case.postcard) {$env:GLASS_POSTCARD_REPORT=$priorReport}
    }
    $states=[Collections.ArrayList]::new()
    $held = $false
    try {
        for ($i=0;$i -lt 80;$i++) {
            Start-Sleep -Milliseconds 150
            $app.Refresh()
            if ($app.HasExited) {throw 'Example exited early'}
            $handle = $app.MainWindowHandle
            if ($handle -ne [IntPtr]::Zero) {break}
        }
        if ($handle -eq [IntPtr]::Zero) {throw 'Missing example window'}
        $null = [StudyWindow]::SetForegroundWindow($handle)
        Start-Sleep -Milliseconds 600
        Confirm-Focus
        if ([StudyWindow]::GetDpiForWindow($handle) -ne 96) {throw 'Expected 96 DPI'}
        [long]$origin=0
        if (![StudyWindow]::ClientToScreen($handle,[ref]$origin)) {throw 'Missing client origin'}
        $left=[BitConverter]::ToInt32([BitConverter]::GetBytes($origin),0)
        $top=[BitConverter]::ToInt32([BitConverter]::GetBytes($origin),4)
        # A foreground HWND and the first UIA tree can precede the D3D frame.
        # Gate the first input on the client background.
        # The shape chart is black outside the three lenses. Probe the
        # center of its first ellipse so a clear framebuffer cannot pass.
        $probeOffset = if ($case.shapes) {80} else {8}
        $probe = [Drawing.Bitmap]::new(1,1)
        $dc = [Drawing.Graphics]::FromImage($probe)
        try {
            for ($i=0;$i -lt 150;$i++) {
                Confirm-Focus
                $dc.CopyFromScreen(($left+$probeOffset),($top+$probeOffset),0,0,$probe.Size)
                $pixel = $probe.GetPixel(0,0)
                if ($pixel.R -gt 12 -or $pixel.G -gt 12 -or $pixel.B -gt 12) {break}
                Start-Sleep -Milliseconds 100
            }
            if ($i -eq 150) {throw "No content in $mode"}
        } finally {
            $dc.Dispose()
            $probe.Dispose()
        }
        foreach ($line in $case.steps) {
            Write-Output "$mode $line"
            $name,$action,$one,$two=$line -split ' '
            Confirm-Focus
            if ($case.studio -and $action -eq 'minimize') {
                if (![StudyWindow]::ShowWindowAsync($handle,6)) {throw 'Cannot minimize the study window'}
            } elseif ($case.studio -and $action -eq 'native-close') {
                if (![StudyWindow]::PostMessage($handle,0x10,[IntPtr]::Zero,[IntPtr]::Zero)) {throw 'Cannot close the study window'}
            } elseif ($action -in @('invoke','click','hold-item')) {
                $label=if ($case.toolbar -or $trace) {$one.Replace('_',' ')} elseif ($action -eq 'click' -or $one -eq 'action') {$case.text[2]} else {$one}
                $peer=Get-Peers | Where-Object {
                    $_.Current.Name -eq $label -and $_.Current.ControlType.ProgrammaticName -ne 'ControlType.Menu'
                } | Select-Object -First 1
                if (!$peer) {throw "Missing accessible $label"}
                if ($action -ne 'invoke') {
                    $box=$peer.Current.BoundingRectangle
                    $x=$box.X-$left+$box.Width/2
                    $y=$box.Y-$top+$box.Height/2
                    if ($action -eq 'click') {
                        Click-Point $x $y
                    } else {
                        Move-Pointer $x $y
                        Press-Button 2
                        $held=$true
                    }
                } else {
                    $pattern=$null
                    if ($peer.TryGetCurrentPattern([Windows.Automation.InvokePattern]::Pattern,[ref]$pattern)) {
                        $pattern.Invoke()
                    } else {
                        $peer.GetCurrentPattern([Windows.Automation.SelectionItemPattern]::Pattern).Select()
                    }
                }
            } elseif ($action -eq 'edit') {
                if ($one -notmatch '^[a-zA-Z]+$') {throw 'Expected plain test text'}
                [Windows.Forms.SendKeys]::SendWait('^a')
                [Windows.Forms.SendKeys]::SendWait($one)
            } elseif ($action -eq 'wheel') {
                Move-Pointer 150 80
                [StudyWindow]::mouse_event(2048,0,0,4294966096,[UIntPtr]::Zero)
            } elseif ($action -eq 'move') {
                Move-Pointer $one $two
            } elseif ($action -eq 'wait') {
                Start-Sleep -Milliseconds ([int]$one)
            } elseif ($action -eq 'hold') {
                Move-Pointer $one $two
                Press-Button 2
                $held=$true
            } elseif ($action -eq 'release') {
                Press-Button 4
                $held=$false
            } elseif ($one) {
                Click-Point $action $one
            } elseif ($action) {
                $key=if ($keys.ContainsKey($action)) {$keys[$action]} else {$action}
                [Windows.Forms.SendKeys]::SendWait($key)
            }
            if ($case.mode -eq 'inherited' -and $name -eq 'clock') {
                Start-Sleep -Milliseconds 1650
            } elseif ($trace -or ($case.toolbar -and $case.toolbar[0] -eq 'custom')) {
                Start-Sleep -Milliseconds 510
            } else {
                Start-Sleep -Milliseconds 300
            }
            if ($case.studio -or $case.postcard -or $case.shapes) {
                $expected = $case.front.$name
                $processFilter = [Windows.Automation.PropertyCondition]::new(
                    [Windows.Automation.AutomationElement]::ProcessIdProperty, [int]$app.Id)
                for ($i=0;$i -lt 40;$i++) {
                    $handle = [StudyWindow]::GetForegroundWindow()
                    $front = [Windows.Automation.AutomationElement]::FromHandle($handle).Current
                    if ($front.ProcessId -eq $app.Id -and $front.Name -eq $expected) {break}
                    Start-Sleep -Milliseconds 140
                }
                if ($i -eq 40) {throw "Expected $expected at $name"}
                Start-Sleep -Milliseconds 250
                $visible = [Windows.Automation.AutomationElement]::RootElement.FindAll(
                    [Windows.Automation.TreeScope]::Children, $processFilter)
                $count = @($visible | Where-Object {$_.Current.Name -in $case.titles}).Count
                [long]$origin=0
                if (![StudyWindow]::ClientToScreen($handle,[ref]$origin)) {throw 'Missing client origin'}
                $left=[BitConverter]::ToInt32([BitConverter]::GetBytes($origin),0)
                $top=[BitConverter]::ToInt32([BitConverter]::GetBytes($origin),4)
                [int[]]$rectangle = @(0,0,0,0)
                if (![StudyWindow]::GetClientRect($handle,$rectangle)) {throw 'Missing client size'}
                $case.width=$rectangle[2]
                $case.height=$rectangle[3]
            }
            Confirm-Focus
            $peers=@(Read-Peers)
            $log=Get-Content -Encoding UTF8 (Join-Path $folder 'app.log')
            if ($case.studio -or $case.postcard -or $case.shapes) {
                $status=[ordered]@{title=$front.Name;window=$handle.ToInt64();windows=$count}
            } elseif ($case.contours) {
                $events=@($log | Where-Object {$_.StartsWith('path hit ')} | ForEach-Object {$_.Substring(9)})
                $status=[ordered]@{hits=$events}
            } elseif ($trace) {
                $prefix=if ($case.sidebar) {'sidebar state '} elseif ($case.desk) {'desk state '} else {"$mode state "}
                $message=$log | Where-Object {$_.StartsWith($prefix)} | Select-Object -Last 1
                if (!$message) {throw "Missing $mode state at $name"}
                $status=$message.Substring($prefix.Length) | ConvertFrom-Json
            } elseif ($case.form) {
                $pane=$log | Where-Object {$_ -match '^form pane '} | Select-Object -Last 1
                if (!$pane) {throw "Missing form state at $name"}
                $fields=$pane -split ' '
                $hits=@($log | Where-Object {$_ -match '^group hit '} | ForEach-Object {[int]($_ -split ' ')[2]})
                $status=[ordered]@{width=[int]$fields[2];rtl=$fields[3] -eq 'true';large=$fields[4] -eq 'true';hits=$hits}
            } elseif ($case.toolbar) {
                $pane=$log | Where-Object {$_ -match '^toolbar pane '} | Select-Object -Last 1
                if (!$pane) {throw "Missing toolbar state at $name"}
                $calls=@($log | Where-Object {$_ -match '^toolbar action '} | ForEach-Object {$_ -replace '^toolbar action ',''})
                $status=[ordered]@{width=[double]($pane -replace '^toolbar pane ','');calls=$calls}
            } else {
                # Strip the FileSystem provider metadata before serializing each line.
                $status=[string]($log | Where-Object {$_ -match '^(search state |recovery calls )'} | Select-Object -Last 1)
                if (!$status) {throw "Missing host state at $name"}
            }
            $null=$states.Add([ordered]@{step=$name;status=$status;peers=$peers})
            $bitmap = [Drawing.Bitmap]::new($case.width,$case.height)
            $graphics = [Drawing.Graphics]::FromImage($bitmap)
            try {
                $graphics.CopyFromScreen($left,$top,0,0,$bitmap.Size)
                $bitmap.Save((Join-Path $folder "$name.png"),[Drawing.Imaging.ImageFormat]::Png)
            } finally {
                $graphics.Dispose()
                $bitmap.Dispose()
            }
        }
    } finally {
        if ($held) {Press-Button 4}
        if (!$app.HasExited) { $null=$app.CloseMainWindow() }
        if (!$app.WaitForExit(3000)) { $app.Kill() }
        $app.Dispose()
        # Serialize once, after input and screenshot capture. Rewriting every
        # preceding UIA tree on each step delayed the next gesture.
        if ($states.Count) {
            ConvertTo-Json -InputObject $states.ToArray() -Depth 5 |
                Set-Content -Encoding UTF8 (Join-Path $folder 'states.json')
        }
    }
}
