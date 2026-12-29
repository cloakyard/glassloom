# Toolbar spacers and custom overflow on macOS

The [adaptive toolbar](../../../../crates/glassloom/src/toolbar/adaptive.rs) accepts `.overflow_group(group)` for commands that stay in More. One command becomes a row, several become a submenu and an empty group reserves no space. At narrow widths the same More button hosts displaced commands first.

The [results](results.json) cover 332 hidden Metal frames from December 29, 2026 on [macOS 27.3.1, build 26C91, Xcode 27.3](host.txt), Apple M2 Max. We ran the [GPUI replay](../../../../reference/interaction/ToolbarReplay.rs) with a 640 × 280 pt window at 2× in Light and Dark, each left to right and right to left. Increase Contrast and Reduce Transparency were off. Each step records command receipts, tracked focus, a PNG and the [live AppKit peers](../../../../reference/interaction/ToolbarPeers.m) after the render update releases retired views. Inputs were synthetic GPUI keys, pointer events, focus traversal, contact events and direct AppKit accessibility presses.

## What failed before

The [earlier probes](before.json) isolate two failures in each configuration. After a resize restored Save, a new focus request for More immediately returned to Save. Down and Return failed to duplicate the trip. The toolbar now consumes the saved target on restoration. Separately, the active AppKit menu exposed itself as disabled while its rows accepted input. The container now reports availability independently of individual commands. Compare the `restore`, `menu`, `begin` and `duplicate` steps in [the corrected replay](light/ltr/custom.json).

## Geometry and input

- The [SwiftUI window](../../../../reference/interaction/AdaptiveToolbar.swift) on [macOS 26.7.3](../../../interaction/adaptive-toolbar/swiftui/host.txt) recorded toolbar membership, menu order and icon positions at 1× with reduced motion and transparency. We compared visible groups and horizontal centers at 640, 560, 540, 520, 440, 400, 360, 320, 280, 240, 200 and 640 pt. All 76 direct checks and 76 checks against mirrored coordinates passed within 1.5 pt. The desktop replay uses uniform markers inside real buttons to check paint against their 36 pt targets. The native reference covers the trailing placement. The mirrored and bottom placements are layout checks.
- A [10.5 pt fixed gap](light/ltr/fixed-wide.png) accepted no clicks and acquired no accessibility peer. When Previous moved into More at 284 pt, the orphaned gap disappeared. Focus traversal skipped disabled Copy in both directions. Mouse and AppKit attempts to activate Copy produced no command. Pin and Share each fired once.
- [Two flexible gaps](dark/rtl/flex-wide.png) kept Pin within 0.25 pt of the midpoint between Previous and Next. On shrinking from 535.5 to 416, 244 and 140 pt, focus moved from Pin to More. At 255 pt it stayed on More. At 535.5 pt Pin returned and Space activated it once.
- The [SwiftUI catalog](../../../../reference/catalog/GesturePage.swift) and its [iPhone](../../../interaction/apple-27/catalog/0.3/sequence/iPhone.json) and [iPad](../../../interaction/apple-27/catalog/0.3/sequence/iPad.json) XCTest recordings on 27.3 (24C64) supply the Save and Duplicate trip behavior. In Glassloom, Save fits beside More at 232 pt, collapses at 231.5 pt and returns at 244 pt after the 12 pt restoration margin. Each run produced six custom scenario commands across keyboard, AppKit and pointer paths, including two inline Save calls. A [submenu](light/ltr/custom-skip.png) skipped Copy. Resizing during a press cancelled the late release. Removing the custom commands returned focus to Save.
- The [contact replay](dark/rtl/touch.json) cancelled a press, opened More, selected Duplicate trip, interrupted a second press with a resize and successfully retried in the combined menu. The two selections fired once each. Menu rows measured 24 pt with a pointer and [44 pt with contact input](dark/rtl/touch-settled.png). The verifier checks the painted selection against each focused row in stationary panels.

## Motion and limits

Samples began at release, 80–85 ms, 184–190 ms, 262–266 ms and 486–498 ms. The grader counts pixels below the 52 pt bar that differ from the plain background by at least ten grayscale levels. Each run began with zero, showed more at the middle sample than the early one, then expanded again at the late sample. Rows appeared after the early sample. PNG encoding ran after collection. These measurements describe the reveal in a hidden window. They do not measure frame rate, physical input latency or native animation timing.

The width changes resize a pane within a fixed window. Live edge dragging, VoiceOver speech, checked command names, exact glass appearance, and the Linux and Windows paths remain outside this run.

## Repeat

With Python, Pillow and NumPy, run the [verifier](../../../../scripts/verify-desktop-toolbar.py) from the repository root. The last two commands require a 2× Mac configured as above and the same toolchain as the [hidden inspector](../../../../scripts/inspect-macos.py). Timing and pixel counts may differ in a fresh run.

```sh
python3 scripts/verify-desktop-toolbar.py | diff -u evidence/verification/toolbar-overflow/mac/results.json -
folder="$(mktemp -d)/toolbar"
python3 scripts/verify-desktop-toolbar.py --capture "$folder"
python3 scripts/verify-desktop-toolbar.py --captures "$folder"
```
