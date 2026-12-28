# Loaded only by Run-Glassloom.ps1 -Touch in the temporary Edge profile.
function Send-Contact([string]$action,$point) {
    $script:stage = $action
    $points = @()
    if ($point) { $points += @{x=$point.x;y=$point.y;id=1} }
    $null = Invoke-EdgeCommand 'Input.dispatchTouchEvent' @{type=$action;touchPoints=$points}
}
function Test-Touch {
    $null = Invoke-EdgeCommand 'Emulation.setTouchEmulationEnabled' @{enabled=$true;maxTouchPoints=2}
    $script:trace.input = 'CDP touch, emulated CSS pixel ratio and motion preference'
    foreach ($percent in @(100,125,150,200)) {
        $prefix = 'scale-' + $percent
        $scale = $percent / 100.0
        $reduced = $percent -ge 150
        $motion = if ($reduced) { 'reduce' } else { 'no-preference' }
        $null = Invoke-EdgeCommand 'Emulation.setDeviceMetricsOverride' @{width=390;height=720;deviceScaleFactor=$scale;mobile=$false}

        Open-Example '/index.html?glass' 'dark' $motion
        $fader = Test-State $prefix 'touch-fader'
        if ($fader.viewport[2] -ne $scale -or $fader.reduced -ne $reduced -or $fader.touchPoints -lt 1) {
            throw 'Unexpected fader environment'
        }
        $field = $fader.points.volume
        if ($field.width -lt 44 -or $field.height -lt 44) { throw 'Small fader target' }
        Send-Contact 'touchStart' $fader.points.auto
        Send-Contact 'touchEnd'
        $before = Test-State $prefix 'touch-auto'
        Send-Contact 'touchStart' $fader.points.swap
        Send-Contact 'touchEnd'
        $after = Test-State $prefix 'touch-reverse'
        if (($before.pixel -join ',') -eq ($after.pixel -join ',')) { throw 'Backdrop stayed unchanged' }

        # Cross both stops while held. A cancellation must restore Regular
        # and leave no change event. A second drag commits exactly once.
        $high = @{x=$field.x;y=($field.y - $field.height/2 - 20)}
        $low = @{x=$field.x;y=($field.y + $field.height/2 + 20)}
        Send-Contact 'touchStart' $field
        Start-Sleep -Milliseconds 230
        $null = Test-State $prefix 'touch-hold'
        Send-Contact 'touchMove' $high
        $null = Test-State $prefix 'touch-high'
        Send-Contact 'touchMove' $low
        $null = Test-State $prefix 'touch-low'
        Send-Contact 'touchCancel'
        $null = Test-State $prefix 'touch-rollback'
        Send-Contact 'touchStart' $field
        Send-Contact 'touchMove' $high
        Send-Contact 'touchEnd'
        $commit = Test-State $prefix 'touch-commit'
        if (($commit.changes -join ',') -ne '100') { throw 'Unexpected slider commit' }

        Open-Example '/explore.html' 'light' $motion
        $tabs = Test-State $prefix 'touch-tabs'
        if ($tabs.viewport[2] -ne $scale -or $tabs.reduced -ne $reduced -or $tabs.touchPoints -lt 1) {
            throw 'Unexpected tab environment'
        }
        foreach ($tab in @($tabs.points.guide,$tabs.points.route,$tabs.points.saved)) {
            if ($tab.width -lt 44 -or $tab.height -lt 44) { throw 'Small tab target' }
        }
        # Move the face without selecting the panel. Cancel once, then drag
        # past Route and back to it before lifting.
        Send-Contact 'touchStart' $tabs.points.guide
        Start-Sleep -Milliseconds 240
        Send-Contact 'touchMove' $tabs.points.saved
        $null = Test-State $prefix 'touch-preview'
        Save-View ($prefix + '-preview')
        Send-Contact 'touchCancel'
        $null = Test-State $prefix 'touch-cancel'
        Send-Contact 'touchStart' $tabs.points.guide
        Send-Contact 'touchMove' $tabs.points.saved
        Send-Contact 'touchMove' $tabs.points.route
        $null = Test-State $prefix 'touch-return'
        Send-Contact 'touchEnd'
        $null = Test-State $prefix 'touch-release'
        Save-View ($prefix + '-release')
    }
}
