# Activating Capture from another Mac app

**Panel placement and activation verified on one Mac. Command menu still window-owned.** The [Lightbox example](../../../crates/glassloom/examples/lightbox/scene.rs) opts into `extra.install_with_panel(w, cx, Self::panel)` on macOS. Clicking the status item in Panel mode opens a nonactivating GPUI panel at the system item. Clicking Next device changes the sample scanner to a tablet without activating Lightbox. Escape, Done, a second status click and clicking the other app all dismiss the panel. The toolbar retains its original focus. The in-window shortcut still opens a popover and supports keyboard traversal.

The [adapter](../../../crates/glassloom/src/extra/mac.rs) uses the same panel builder, controls and popover material as the toolbar. The owning view supplies data and receives edits. The panel subscribes to that view only while open. A window activation observer should check `extra.is_presented_in(w, cx)` before dismissing on focus loss. Otherwise opening the panel from an already-active Lightbox would make its toolbar dismiss the new panel. The existing `install` method remains available for window-only presentations.

## Lost first press

The [old run](before/glassloom.json) on `bd30a2c43` brought Lightbox to the front, then lost the popup and left focus on the window. The [action trace](before/actions.tsv) recorded no import. The replay stopped when Done was unavailable. Two runs reproduced the same first 20 observations.

GPUI schedules AppKit's key-window request asynchronously. The shared menu releases focus if its owner is inactive. Opening during activation let the menu disappear before the first key. [The Mac adapter](../../../crates/glassloom/src/extra/mac.rs) now waits for a key-window notification when necessary. An already active window opens immediately. A new press replaces a pending observer. The adapter ignores a late response after one second to avoid opening an old popup on return. The timeout and dropped-registration path still need targeted tests.

## SwiftUI comparison

On December 30, 2026, two runs on an Apple M2 Max, macOS 27.3.1 (26C91), Xcode 27.3 and the built-in 2× display produced identical accessibility traces for each host. Keyboard Navigation was off. The [driver](../../../reference/interaction/StatusReplay.swift) launched a separate test app with a small window. It posted synthetic Quartz clicks to the actual menu bar after checking the accessibility element and process at the point. It sent keys to the [SwiftUI fixtures](../../../reference/interaction/StatusReference.swift) and inactive Lightbox by process ID, and to foreground Lightbox through Quartz. The tests used the sample scanner and left user device permissions unchanged.

| Observation | SwiftUI | Glassloom |
| --- | --- | --- |
| [Menu](menu.json) dimensions and availability | 129 × 82 pt, only Scan Document enabled | Same bounds size and commands |
| Command menu anchor | 5.5 pt below the system status item | 3.5 pt below the window toolbar trigger |
| [Panel](panel.json) | A separate 288 × 162 pt window, 6.5 pt below the status item | Identical bounds with either app in front |
| Foreground and focus | The other app stays in front. The panel reports window focus. | Same for the panel, including after Tab. The command menu activates Lightbox. |
| Panel controls | Next device is 95.5 × 24 pt. Done is 56 × 24 pt. | Next device is 96 × 24 pt. Done matches. Same leading edges. |
| [Selection](menu.log) | One Scan Document activation | [One Field record](actions.tsv) |

The [32 Lightbox checkpoints](glassloom.json) include activation from both apps, a right click, dismissal, a device change and Tab traversal in the toolbar popover. The 19 SwiftUI checkpoints cover both presentation styles. Only one test status item was installed at a time. Three complete runs produced identical traces, including the final run after limiting the lifetime of the panel's owner subscriptions. Settled accessibility state was sampled 400 ms after each input.

### Visual check

These separate window captures show the [SwiftUI reference](swiftui-panel.png), [Lightbox scanner](glassloom-panel.png) and [tablet after Next device](glassloom-refreshed.png). The SwiftUI fixture contains only the heading and controls. Lightbox adds device and connection details, moving its buttons down. The glass and tint differ visibly. Both panels open without a pointer-induced keyboard ring.

| SwiftUI | Lightbox | After Next device |
| --- | --- | --- |
| ![Reference](swiftui-panel.png) | ![Scanner](glassloom-panel.png) | ![Tablet](glassloom-refreshed.png) |

Detached command routing, Keyboard Navigation enabled, physical input, denied activation, owner teardown, VoiceOver speech, multiple displays, presentation timing and optical matching remain open. The recorded grader expects Keyboard Navigation off.

## Repeat

Use the [prepared environment](../../../docs/integration.md) and a logged-in Mac desktop with room for Capture in the status area. The live replay requires Accessibility permission and an uninterrupted foreground session. It stops if the click target belongs to a different process.

```sh
cargo build --locked -p glassloom --example lightbox
out=$(mktemp -d)
swiftc -parse-as-library reference/interaction/StatusReference.swift -o "$out/reference"
swiftc reference/interaction/StatusReplay.swift -o "$out/replay"
"$out/replay" "$out/reference" "${CARGO_TARGET_DIR:-target}/debug/examples/lightbox" "$out/result"
python3 scripts/verify-status-mac.py "$out/result"
```

Run `python3 scripts/verify-status-mac.py` and `python3 scripts/test_status_mac.py` for the recorded comparisons and negative controls. The separate [39-state desktop study](../../interaction/lightbox/README.md) still covers the in-window trigger and toolbar changes.
