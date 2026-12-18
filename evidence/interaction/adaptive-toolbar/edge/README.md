# Dragging the window edge

After a collapse, a SwiftUI toolbar brings Add back at **537 pt during a drag** and **549 pt after a programmed resize**. At 540 pt on the return trip, compare [SwiftUI](swiftui/edge/held-8.png), [the old toolbar](before/mac/held-8.png) and [the revised toolbar](mac/edge/held-8.png). The five surviving actions also stay put while More is visible.

## Reproduce the comparison

From the repository root, with NumPy and Pillow installed, run the following commands.

```sh
python3 scripts/verify-toolbar-edge.py
python3 scripts/verify-toolbar-edge.py --linux evidence/interaction/adaptive-toolbar/edge/repeat
python3 scripts/verify-toolbar-resize.py
```

The [edge verifier](../../../../scripts/verify-toolbar-edge.py) recomputes [results.json](results.json) from images, traces and app logs. It checks that each earlier backend still demonstrates a command mismatch. The [programmed sweep](../resize/README.md) exercises application requests separately. To record new drags on Linux, run `scripts/compare-adaptive-toolbar-linux --edge` with the [Linux capture tools](../../../../ports/linux/capture) available. The [desktop workflow](../../../../.github/workflows/toolbar.yml) runs SwiftUI and the Mac and Windows examples on dedicated runners.

The [driver](../../../../scripts/record-toolbar-edge.py) operates the right border of a 640 pt window at 1×. It keeps the pointer down through ten stops in the first stroke, including a trip to 360 pt and back. It then releases immediately after each of four quicker movements. The last stroke reverses direction without a mouse-up. A second run holds at 532 pt, then each point from 536 through 549, then 552. No key presses, extra clicks or application repaint requests follow a release.

- Each `trace.json` retains the requested width, image width, elapsed milliseconds when capture began, number of log entries and the latest entry at capture completion. Each `app.log` retains only the edge entries. A row in that log describes the app's state and cannot establish when a frame reached the screen.
- The [SwiftUI run](swiftui/edge/trace.json) logs live resize state and installed commands. The [one-point drag](swiftui/fine/trace.json) repeats with [Keyboard Navigation enabled](swiftui/keyboard/fine/trace.json). The [programmed walks](swiftui/steps.json) and [their keyboard repeat](swiftui/keyboard/steps.json) include jumps, reversals and different step intervals.
- Glassloom logs the focused action and coordinates of inline actions. The verifier checks the plus or chevrons independently of their position. It compares painted centers with logged positions within 2 pt and with SwiftUI within 3 pt at matching widths. The desktop can hide focus during a grab. The ring must be back on Share or More in the settled frame.
- Capture of `release-N` starts about 140 ms after mouse-up. Capture of `settled-N` starts another 650 ms after the first capture finishes. The first image can still be changing. For example, [SwiftUI reported six commands](swiftui/edge/trace.json) when only the navigation glyphs appeared in [release-2](swiftui/edge/release-2.png). All six appeared in [settled-2](swiftui/edge/settled-2.png).

An additional [SwiftUI run](https://github.com/cloakyard/glassloom/actions/runs/49198195712) returned [all three empty capsules](timing/swiftui/edge/release-2.png) before [the six icons appeared](timing/swiftui/edge/settled-2.png). The [regression test](../../../../scripts/test_toolbar_edge.py) checks that the early observation reports zero visible icons. It also replaces only the settled image in a temporary copy and requires that comparison to fail.

## Desktop observations

The revised toolbar matched the expected commands at all 160 observed client widths across Mac, Windows, X11 and Wayland. All 24 settled release images had the expected commands and focus. The 149 frames with equal widths and complete reference icon sets had a maximum center difference of 1.5 pt. Eight observations had different widths on Wayland. In the other three the native release image had fewer icons than the log reported.

The [original hosted run](https://github.com/cloakyard/glassloom/actions/runs/49194250082) supplies the SwiftUI reference and the Mac and Windows baselines. Windows Server originally showed only an outline while dragging. The old [settled 540 pt frame](before/windows/settled-2.png) shows the mismatch after the client resized. The [new driver](windows/edge/drag.json) temporarily enables full-window dragging and checks the restored setting on exit.

In the [first comparison of the revised toolbar](https://github.com/cloakyard/glassloom/actions/runs/49195353345), a Windows desktop copy included a strip of the runner console across the first held frame at 532 pt. The comparison failed. [Waiting for the compositor](https://github.com/cloakyard/glassloom/actions/runs/49196255076) still produced a partial desktop copy. The [passing run](https://github.com/cloakyard/glassloom/actions/runs/49196712654) supplies the Mac and Windows frames. Stable Windows captures include layered windows and retry for up to a second if the blank margin left of the title is missing. They never retry based on the commands or focus. The first held stop needed [one extra read](windows/edge/trace.json) in the wide sweep and [three](windows/fine/trace.json) in the fine sweep. Initial release captures skip the wait and retries.

The Linux recordings used Xvfb with Xfwm4 and headless Sway. On X11 the first read during startup was black. Both [the first read](linux/x11/edge/start-first.png) and [the visible window](linux/x11/edge/start.png) are retained. The driver waits for the initial window before pressing the pointer.

The [Wayland trace](linux/wayland/edge/trace.json) shows settled widths of 552, 408, 514, 590 and 589 pt for targets of 552, 360, 540, 640 and 640 pt. The verifier requires the requested width at every held stop. After a rapid release it grades commands at the actual width and compares icon centers to SwiftUI only at equal widths. In a separate [protocol trace](timing/wayland/configure.txt) the last configure for a rapid shrink requested 408 pt. The client never received 360 pt on that stroke.

A separate [Linux repeat](repeat/wayland/edge/trace.json) added 80 observations. X11 hit the same targets. Sway delivered 552, 384, 540, 615 and 589 pt. Three initial images lagged behind the log, including [the return to 540 pt](repeat/wayland/edge/release-2.png). All three caught up without further input, as in [this settled frame](repeat/wayland/edge/settled-2.png).

A development run also caught a late Wayland frame on reversal. The [first image](timing/wayland/release-4.png) still had focus at x = 460 while the [log](timing/wayland/observations.json) reported Share at 537. The [settled image](timing/wayland/settled-4.png) caught up without additional input. These observations leave presentation latency, physical displays, other scales, spoken feedback and other toolbar configurations open.
