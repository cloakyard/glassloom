# Activating Capture from another Mac app

**Partial.** Clicking the native Capture status item from another app now opens the [Lightbox](../../../crates/glassloom/examples/lightbox/scene.rs) menu on the first press. Down skips the disabled Take Photo command and selects Scan Document. Return imports one sample. Escape, Done and a second status press return focus to Capture. Switching to the other app closes either presentation.

## Lost first press

The [old run](before/glassloom.json) on `bd30a2c43` brought Lightbox to the front, then lost the popup and left focus on the window. The [action trace](before/actions.tsv) recorded no import. The replay stopped when Done was unavailable. Two runs reproduced the same first 20 observations.

GPUI schedules AppKit's key-window request asynchronously. The shared menu releases focus if its owner is inactive. Opening during activation let the menu disappear before the first key. [The Mac adapter](../../../crates/glassloom/src/extra/mac.rs) now waits for a key-window notification when necessary. An already active window opens immediately. A new press replaces a pending observer. The adapter ignores a late response after one second to avoid opening an old popup on return. The timeout and dropped-registration path still need targeted tests.

## SwiftUI comparison

On December 30, 2026, two runs on an Apple M2 Max, macOS 27.3.1 (26C91), Xcode 27.3 and the built-in 2× display produced identical accessibility traces for each host. The [driver](../../../reference/interaction/StatusReplay.swift) launched a separate test app with a small window. It posted synthetic Quartz clicks to the actual menu bar after checking the accessibility element and process at the point. It sent keys to the [SwiftUI fixtures](../../../reference/interaction/StatusReference.swift) by process ID and to the foreground Lightbox through Quartz. The tests used the sample scanner and left user device permissions unchanged.

| Observation | SwiftUI | Glassloom |
| --- | --- | --- |
| [Menu](menu.json) dimensions and availability | 129 × 82 pt, only Scan Document enabled | Same bounds size and commands |
| Anchor | 5.5 pt below the system status item | 3.5 pt below the window toolbar trigger |
| [Panel](panel.json) | A separate 288 × 162 pt window with Next device and Done | Both controls in the owning window |
| Foreground and focus | The other app stays in front. The panel reports window focus. | Lightbox activates. The panel focuses Next device, Tab moves to Done, another Tab wraps. |
| [Selection](menu.log) | One Scan Document activation | [One Field record](actions.tsv) |

The [25 Lightbox checkpoints](glassloom.json) include a right click, leaving the menu open while activating the other window, reactivation and panel dismissal on deactivation. The 19 SwiftUI checkpoints cover both presentation styles. Only one test status item was installed at a time. The traces measure settled accessibility state, with a 400 ms wait after each input. Detached placement, foreground ownership, physical input, denied activation, VoiceOver speech, multiple displays and presentation timing remain open. These tests do not compare optics.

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
