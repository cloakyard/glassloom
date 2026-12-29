# Elastic refresh while loading

The largest [earlier return error](../results.json) started before lift. On a 120 pt pull, the [iPhone 17 SwiftUI recording](../../refresh-handoff/return/swiftui/iPhone-17.json) showed 110 pt of recognized travel and 110 pt of row displacement. Glassloom released from 85.55 pt. Both the phone and [iPad A16](../../refresh-handoff/return/swiftui/iPad-A16.json) traces briefly show direct tracking after activation. On longer pulls SwiftUI resumes resistance near 120 pt of recognized travel. In one phone trace the finger moved from 118 to 122 pt while the row moved back from 118 to 91 pt.

The [Rust](../../../../crates/glassloom/src/refresh/motion.rs) and [Web](../../../../ports/web/refresh.mjs) controllers now ease resistance from the actual crossing sample. A cubic transition centered on twice the 60 pt direct travel rejoins the original curve on long pulls. Its slope in normalized travel `u` is `(2 − 3u)²`, so a downward drag never moves the row backward. This deliberately smooths the observed step. Reversing retraces the same positions. A hold cannot advance the transition or request a second refresh. Even with an early custom threshold, displacement stays within direct travel.

## Replay on December 29, 2026

The [reference captures](../../refresh-handoff/return/README.md) used SwiftUI, iOS and iPadOS 27.3 simulators, XCTest press, drag, hold and lift in a 320 × 360 pt pane. This rerun used those saved pan positions and timestamps on macOS 27.3.1, Apple M2 Max. We added 10 pt of pickup, drove the Rust response without a window, and sent synthetic touch input to Chromium 161, Firefox 162 and WebKit 27.2 with a controlled frame clock.

| Absolute position error | Earlier | With loading response |
| --- | ---: | ---: |
| Mean across [554 held and moving samples](../../refresh-handoff/response/after.json) per browser and scale | 2.298 pt | [1.601 pt](response.json) |
| Worst held or moving sample | 29.502 pt | 19.098 pt |
| Worst pre-activation sample in that replay | 0.246 pt | 0.246 pt |
| Mean across [1,261 return frames](../results.json) | 1.098 pt | [0.836 pt](results.json) |
| Worst return frame | 24.452 pt | 12.518 pt |
| Mean with [release heights normalized](../../refresh-handoff/return/after.json) | 0.415 pt | [0.357 pt](return.json) |

The [shared replay](results.json) also checks the 607 pre-activation and 217 post-activation moves separately. Their mean errors were 0.033 and 4.599 pt. All 68 decisions agreed across standard and reduced motion. Each browser stayed within 0.000011 pt of Rust across 4,374 observations. Reduced motion queued no return frames. The [gesture handoff report](../../refresh-handoff/after.json) reproduced byte for byte.

The discrepancy around the native inset change remains visible in the measurements. The replay uses the same recorded samples that informed the curve. Fresh simulator input, GPUI window dispatch, rendered spinner behavior, physical touch and presentation latency remain unverified here.

## Reproduce

Use the site dependencies and installed Playwright browsers. The Node checks also accept an extracted Web module directory as the first argument.

```sh
python3 scripts/check-control-defaults.py
cargo test --locked -p glassloom --lib refresh::
node scripts/check-refresh-desktop.mjs
node site/scripts/test-refresh-response.mjs
node site/scripts/test-refresh-return.mjs
node site/scripts/test-refresh-handoff.mjs
```
