# Toolbar touches between paints

A toolbar action could see only the synthetic mouse pair at lift if the whole touch fit between layouts. A quick tap then produced little or no lift or tint. The [touch observer](../../../../../crates/glassloom/src/button/touch_lift.rs) now starts [toolbar feedback](../../../../../crates/glassloom/src/toolbar_highlight.rs) at the winning contact's original down time. Cancellation ends the preview without arming the action. The shared outline still takes its lift from the two member buttons.

## Missed-paint replay

On macOS 27.3.1 (26C91), the [Rust fixture](replay.rs) uses 432 recorded contact clocks in 288 sequences from the [six glass button studies](../README.md). XCTest drove iPhone 17 and iPad A16 simulators with iOS and iPadOS 27.3 (24C64) in light and dark appearances. This exercise reuses their delivery times to test toolbar scheduling. It does not compare toolbar pixels with standalone SwiftUI buttons.

For each sequence, one model receives a layout at every touch down. Two other models skip every held layout. The previous schedule learns of the touch at the synthetic click, while the current schedule sees the accepted preview immediately. The two synthetic mouse edges use the same timestamp or a simulated 500 µs gap. Both fit inside the shortest recorded gap between taps, 1.092 ms.

The numbers are mean absolute differences from the model with immediate layout, on the toolbar's 0–1 lift scale. With the corrected schedule, all release samples also matched tint and animation state exactly. All interrupted returns matched incoming velocity and tint.

| Spacing between synthetic edges | 144 regrips, previous → current | 6,519 release samples, previous → current |
| --- | ---: | ---: |
| 0 µs | 0.996903 → 0 | 0.094320 → 0 |
| 500 µs | 0.941877 → 0 | 0.077840 → 0 |

Separate Rust tests exercise both orientations of the paired outline, a cancelled preview, stale callbacks, pointer takeover and reduced motion. The fixture runs on the CPU without GPUI event dispatch, a display or a physical touchscreen. It does not establish presentation latency or SwiftUI visual fidelity.

## Repeat on macOS

After preparing GPUI, run from the repository root. The temporary archive keeps the recorder out of release builds.

```sh
(
  set -e
  export BUTTON_CLOCKS="$PWD/evidence/interaction/apple-27/buttons"
  scratch=$(mktemp -d)
  trap 'rm -rf "$scratch"' EXIT
  git archive HEAD Cargo.toml Cargo.lock build.rs src crates/glassloom | tar -x -C "$scratch"
  ln -s "$PWD/.deps" "$scratch/.deps"
  cat "$BUTTON_CLOCKS/toolbar/replay.rs" >> "$scratch/crates/glassloom/src/toolbar_highlight.rs"
  cd "$scratch"
  CARGO_PROFILE_DEV_DEBUG=0 CARGO_INCREMENTAL=0 cargo test --locked -p glassloom --lib recorded_toolbar_contacts -- --nocapture
)
```
