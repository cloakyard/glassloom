# Adjacent touch menus

Two 138 × 46 pt menus sit 6 pt apart. Open Edit, then tap the original center of View. The visible Apply Edit row can occupy that point. The [original Web result](../switch/overlap-iPhone-17.json) also occurs in SwiftUI. Keep the native default to reproduce that behavior. Use [Field Notes’ setting](../../../../site/src/notebook.ts) when a command bar must allow a direct switch.

## SwiftUI reference

The [app](../../../../reference/search-web/MenuPair.swift) uses two SwiftUI menus with interactive Liquid Glass labels. [XCTest](../../../../reference/search-web/MenuPairTests.swift) recorded both original button frames and the settled row, then tapped the neighboring button’s original center. On December 29, 2026, portrait [iPhone 17](swiftui/iPhone-17.json) and [iPad A16](swiftui/iPad-A16.json) simulators ran iOS and iPadOS 27.3 on macOS 27.3.1 with Xcode 27.3. Both top and bottom placements were repeated in both layout directions.

All eight taps ran Edit. At the top left the target point was (225, 107) pt. The phone row began at approximately (27, 93.33) with a 250 × 42 pt accessibility frame. The tablet row began at (11.5, 92) with a 224 × 38 pt frame. These observations establish the action and accessibility bounds. They do not establish pixel parity or animation timing.

## Web controls

[Chromium, Firefox and WebKit](../../../../site/scripts/test-menu-pair.mjs) ran at 402 × 874 CSS px at 3× and 820 × 1180 at 2× on the same Mac. Touch input targeted screen coordinates. The [earlier build](before.jsonl) ignored the new option. All 192 trials requesting protected placement found a covered target. Both builds passed all 48 default checks.

| Revised behavior | [Passing trials](after.jsonl) |
| --- | ---: |
| Native default runs the visible command | 48/48 |
| Switch from Edit to View | 48/48 |
| Switch from View to Edit | 48/48 |
| Keep 36 items scrollable and clear the height limit for the keyboard | 48/48 |
| Switch 130 ms into the reveal on a paused clock | 24/24 |
| Resize between wide and narrow bars while open | 24/24 |

With `touchPlacement: "avoid-overlap"` the [controller](../../../../ports/web/commands.mjs) tests the final panel against visible sibling buttons. It keeps the existing placement when they are clear. On collision it moves below or above the bar and limits height if necessary. A visibly separate opener keeps its ink throughout the reveal and return. In a viewport too short for one usable detached row, placement falls back to the native behavior.

In [iPhone](iPhone-17.json) and [iPad](iPad-A16.json) WKWebView the compact layout passed all 16 switches. The first panel started at (12, 136), leaving a 6 pt gap below the buttons. Four actions used the newly active document. Twelve switches cancelled when the next opener disappeared, was hidden or was disabled. Both devices exercised left-to-right document content and a right-to-left closed shadow root. The tests used the same `glassloom-d411233749c3f088` module as the three desktop engines. Physical touch, VoiceOver speech and pen input remain open.

## Repeat

Run the saved checks anywhere with Python 3.11 or newer. To repeat live, use [the simulator prerequisites](../README.md#repeat-on-ios-and-ipados), close the VMs first and install the site browser dependencies.

```sh
python3 scripts/check-swiftui-menu-pair --check-recorded
python3 scripts/check-webkit-menu-focus --check-recorded
out=$(mktemp -d)
python3 scripts/check-swiftui-menu-pair "$out/native"
node ports/web/build.mjs "$out/package"
node site/scripts/test-menu-pair.mjs "$out/package"
python3 scripts/check-webkit-menu-focus --adjacent "$out/package" "$out/web"
```
