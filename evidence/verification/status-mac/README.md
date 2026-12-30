# Activating Capture from another Mac app

**The status menu and panel both leave the previous app in front.** The [Lightbox example](../../../crates/glassloom/examples/lightbox/scene.rs) opts into `extra.install_with_panel(w, cx, Self::panel)` on macOS. Both surfaces open below the system Capture item in a nonactivating GPUI window. The toolbar and keyboard shortcut still open their in-window versions. Use `extra.install(w, cx)` to keep all surfaces in the owning window.

The [Mac adapter](../../../crates/glassloom/src/extra/mac.rs) uses the same [GlassMenu](../../../crates/glassloom/src/menu.rs), command definitions, panel builder and popover material as the toolbar. The status window fits the measured command list, including disabled rows, key hints and group separators. It omits the toolbar popup's window inset. The owning view supplies data and receives edits. An activation observer should check `extra.is_presented_in(w, cx)` before dismissing on focus loss so its own toolbar cannot dismiss a newly opened status window.

The [press, drag and motion comparison](motion/README.md) checks the first visible frame, the 119 × 24 pt selection, cancellation, release and both Escape fades against SwiftUI.

## Command ownership

A detached menu reads the owning window's focused command path before taking keyboard input. When the owning view calls `cx.notify()`, the registered menu checks its commands again after the owner has drawn the new action handlers. The adapter combines notifications for the same frame. It leaves the popup alone if availability is unchanged. If a highlighted command disappears, its selection clears without choosing another command or restarting the reveal. Dispatch rechecks the original window, focus and action availability. A lost owner, changed focus or unavailable action cancels the request. [The action log](actions.tsv) records three successful imports and all device changes.

| Input in Lightbox | Observed result |
| --- | --- |
| Open from another app, press Down then Return | Only Scan Document was enabled. It imported one Field record. |
| Next device in the panel, reopen the menu, Down twice and click Add Sketch | The tablet enabled Take Photo and Add Sketch. Down skipped Scan Document. One Contour study was imported. |
| Highlight Take Photo, change to Offline via accessibility, then Return | The open menu disabled all three commands. Selection cleared, focus returned to the menu and Return did nothing. |
| Reconnect Camera, press Return, then Down | Take Photo became available again. Return did nothing until a fresh selection. Down highlighted Take Photo. |
| Switch to Tablet, press Down, then switch to Scanner | Take Photo stayed highlighted when Add Sketch became available. Down skipped Scan Document. Switching to Scanner cleared Add Sketch and enabled Scan Document. Return did nothing. A fresh Down selected Scan Document. |
| Hold the mouse on Take Photo, disconnect, reconnect and release | The old press produced no import. A fresh click imported one Delta survey. |
| Change to Camera, highlight Take Photo and move owner focus to Inspector via accessibility | Return dismissed the menu without importing or moving focus back to Capture. |
| Close the owning window via accessibility with the [menu](menu-close.json) or [panel](panel-close.json) open | Both windows and the status item disappeared. The process still answered accessibility queries and the other app stayed in front. A [fresh owner](panel-owner.tsv) registered successfully. |

The [previous disconnect](before/disconnect.json), four consecutive states from the archived replay at `5b7701d72`, left the tablet command state visible until dismissal. This comparison uses accessibility to change the simulated device while the menu owns keyboard focus. It does not measure hardware disconnect latency. An owner that changes focus invalidates dispatch to that new target. Separate focus changes and changes made without an owner notification are outside the live availability check.

## Lost first press

The [old run](before/glassloom.json) on `bd30a2c43` brought Lightbox to the front, then lost the popup and left focus on the window. The [action trace](before/actions.tsv) recorded no import. The replay stopped when Done was unavailable. Two runs reproduced the same first 20 observations.

GPUI schedules AppKit's key-window request asynchronously. The shared menu releases focus if its owner is inactive. Opening during activation let the menu disappear before the first key. [The Mac adapter](../../../crates/glassloom/src/extra/mac.rs) now waits for a key-window notification when necessary. An already active window opens immediately. A new press replaces a pending observer. The adapter ignores a late response after one second to avoid opening an old popup on return. The fallback timeout and dropping a registration while retaining its owner still need targeted tests.

## SwiftUI comparison

On December 30, 2026, two runs on an Apple M2 Max, macOS 27.3.1 (26C91), Xcode 27.3 and the built-in 2× display produced identical accessibility traces for each host. Keyboard Navigation was off. The [driver](../../../reference/interaction/StatusReplay.swift) launched a separate test app with a small window. It posted synthetic Quartz clicks to the actual menu bar after checking the accessibility element and process at the point. It sent keys to the [SwiftUI fixtures](../../../reference/interaction/StatusReference.swift) and inactive Lightbox by process ID, and to foreground Lightbox through Quartz. The tests used sample devices. Direct accessibility actions changed the source, moved owner focus and closed the owner without an intervening outside click.

| Observation | SwiftUI | Glassloom |
| --- | --- | --- |
| [Menu](menu.json) dimensions and availability | 129 × 82 pt, only Scan Document enabled | Same bounds size and commands |
| Command menu anchor | 5.5 pt below the system status item | Identical status bounds. The independent toolbar menu opens 3.5 pt below its trigger. |
| [Panel](panel.json) | A separate 288 × 162 pt window, 6.5 pt below the status item | Identical bounds with either app in front |
| Foreground and focus | The other app stays in front. The panel reports window focus. | Same for both presentations. Tab leaves focus on the panel when Keyboard Navigation is off. |
| Panel controls | Next device is 95.5 × 24 pt. Done is 56 × 24 pt. | Next device is 96 × 24 pt. Done matches. Same leading edges. |
| [Selection](menu.log) | One Scan Document activation | [One Field record](actions.tsv) |

The [77 Lightbox checkpoints](glassloom.json) include activation from both apps, a right click, dismissal, device changes and Tab traversal in the toolbar popover. The 19 SwiftUI checkpoints cover both presentation styles. Only one test status item was installed at a time. Settled accessibility state was sampled 400 ms after each input.

### Visual check

Lightbox window captures show a scanner menu before and after Down. The system switched appearance automatically during testing. Dark was captured during the initial placement check. Light was captured after the focus and teardown checks were added. These images show the isolated glass surface without the desktop behind it.

| Appearance | Open | After Down |
| --- | --- | --- |
| Dark | ![Scanner](menu-dark.png) | ![Scan Document](menu-dark-skip.png) |
| Light | ![Scanner](menu-light.png) | ![Scan Document](menu-light-skip.png) |

These separate window captures show the [SwiftUI reference](swiftui-panel.png), [Lightbox scanner](glassloom-panel.png) and [tablet after Next device](glassloom-refreshed.png). The SwiftUI fixture contains only the heading and controls. Lightbox adds device and connection details, moving its buttons down. The glass and tint differ visibly. Both panels open without a pointer-induced keyboard ring.

| SwiftUI | Lightbox | After Next device |
| --- | --- | --- |
| ![Reference](swiftui-panel.png) | ![Scanner](glassloom-panel.png) | ![Tablet](glassloom-refreshed.png) |

Keyboard Navigation enabled, physical input, denied activation, VoiceOver speech, multiple displays, physical presentation latency and optical matching remain open. Only the scanner commands and basic panel were compared with SwiftUI. The other devices, command replacement during a held press and teardown cases are Lightbox regression checks. The recorded grader expects Keyboard Navigation off.

## Repeat

Use the [prepared environment](../../../docs/integration.md) and a logged-in Mac desktop with room for Capture in the status area. The live replay requires Accessibility permission and an uninterrupted foreground session. It stops if the click target belongs to a different process.

```sh
cargo build --locked -p glassloom --example lightbox
out=$(mktemp -d)
swiftc -parse-as-library reference/interaction/StatusReference.swift -o "$out/reference"
swiftc -parse-as-library reference/interaction/StatusHost.swift reference/interaction/StatusReplay.swift -o "$out/replay"
"$out/replay" "$out/reference" "${CARGO_TARGET_DIR:-target}/debug/examples/lightbox" "$out/result"
python3 scripts/verify-status-mac.py "$out/result"
```

Run `python3 scripts/verify-status-mac.py` and `python3 scripts/test_status_mac.py` for the recorded comparisons and negative controls. The separate [39-state desktop study](../../interaction/lightbox/README.md) still covers the in-window trigger and toolbar changes.
