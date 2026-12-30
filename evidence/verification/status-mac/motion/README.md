# Dragging from Capture on Mac

Holding the system status item, dragging onto Scan Document and releasing imports one image. On [the previous build](before/events.json), the detached menu opened but the highlight never followed the pointer and the command did nothing. Both runs kept a separate test app in front.

| Menu | Open | Down arrow | Drag from the status item |
| --- | --- | --- | --- |
| SwiftUI | ![SwiftUI opener](swiftui-menu/open.png) | ![SwiftUI keyboard](swiftui-menu/skip.png) | ![SwiftUI drag](swiftui-menu/dragged.png) |
| Glassloom | ![Glassloom opener](glass-menu/open.png) | ![Glassloom keyboard](glass-menu/skip.png) | ![Glassloom drag](glass-menu/dragged.png) |
| Earlier Glassloom | ![Previous opener](before/open.png) | ![Previous keyboard](before/skip.png) | ![Previous drag](before/dragged.png) |

The selected row was 119 × 24 pt and started at the same point in both menus. The [AppKit adapter](../../../../crates/glassloom/src/extra/mac.m) listens for mouse movement during the status bar's left drag. The [shared menu](../../../../crates/glassloom/src/menu/contact.rs) checks the painted row, enabled state and selection on release. A plain click leaves the menu open. The monitor ends on release, cancellation or teardown and uses no frame timer.

The [Lightbox trace](glass-menu/events.json) includes two more presses. A lift on disabled Add Sketch without another drag sample cleared the selection. Disconnecting and restoring Scanner during a drag cancelled the command even though it was available again on release. Neither press added an import. The [longer replay](../README.md) covers owner focus, source changes, right click and teardown.

## Appearance and motion

| Host | First open to 90% | Reopen to 90% | Escape 10–90% | Second Escape 10–90% |
| --- | ---: | ---: | ---: | ---: |
| [SwiftUI menu](swiftui-menu/events.json) | 62 ms | 67 ms | 125 ms | 125 ms |
| [Earlier Glassloom menu](before/events.json) | 188 ms | 191 ms | 125 ms | 117 ms |
| [Glassloom menu](glass-menu/events.json) | 68 ms | 53 ms | 133 ms | 125 ms |
| [SwiftUI panel](swiftui-panel/events.json) | 59 ms | 54 ms | 117 ms | 117 ms |
| [Glassloom panel](glass-panel/events.json) | 53 ms | 55 ms | 125 ms | 125 ms |

The [SwiftUI panel](swiftui-panel/open.png) has less content than the [Lightbox panel](glass-panel/open.png). Both Glassloom surfaces appear brighter in these captures. The opaque interiors appear together on the first visible sample in both current menus and both panels. Only the detached command menu changed its entrance. An in-window point menu still uses its own reveal. AppKit animates window dismissal.

These are warmed, application-only ScreenCaptureKit samples from a built-in 2× display on an M2 Max, macOS 27.3.1 (26C91), Xcode 27.3, December 30, 2026. The [driver](../../../../reference/interaction/StatusMotion.swift) uses Quartz mouse and keyboard events and reads accessibility state during a hold and after release. Time starts at event injection. A screen filter excludes unrelated apps and the cursor. Black around a window represents the excluded backdrop. The timing signal is the mean interior alpha, sampled every four points on a 336 × 200 pt crop. Each row of `alpha.png` is an 84 × 50 grid in presentation order with timestamps in `times.json`. The grader checks the transition shape, selection pixels, callbacks and AX state. The individual timings do not estimate physical input latency or establish a performance advantage.

## Repeat the comparison

Run `python3 scripts/verify-status-motion.py` to check the archive. For fresh results use the [Mac prerequisites](../README.md#repeat) with the blue accent, normal contrast, transparency and motion, Accessibility and Screen Recording permissions. Leave the foreground free during the replay.

```sh
cargo build --locked -p glassloom --example lightbox
out=$(mktemp -d)
python3 scripts/verify-status-motion.py --capture "${CARGO_TARGET_DIR:-target}/debug/examples/lightbox" "$out/status"
python3 scripts/verify-status-motion.py "$out/status"
```
