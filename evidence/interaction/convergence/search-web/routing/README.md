# A second press during Search expansion

In the [original build](before.json), a second tap while Search was moving could activate Back before its icon appeared. A tablet tap on the moving magnifier could also hit the button underneath. In the [revised build](after.json) the field receives overlapping taps and the returning tabs stay inert until visible. Escape while holding Back or Close cancels the press and returns to tabs once.

## Phone

The compact fixture uses the [iPhone 17 Search layout](../../search-apple/README.md#iphone-17-ios-273) at 402 × 874 CSS px and 3× scale. The first tap selects Search. A second tap enters editing.

| Check | Before | Revised |
| --- | ---: | ---: |
| Hit tests that found a transparent Back or Close | 42/42 | 0/42 |
| Early presses that dismissed Search | 24/24 | 0/24 |
| Successful Back and Close presses at 120 ms | 24/24 | 24/24 |
| Escape during a held mouse or Space press returned focus to Search exactly once | 0/24 | 24/24 |
| Focus outside the dock stayed there after cancellation | 6/6 | 6/6 |

The test queries the center of Back at 0, 8, 16, 24, 32 and 40 ms after selection. It also checks Close on the first frame of keyboard activation. Playwright clicks and taps at 16 ms for Back and at 0 ms for Close, then retries each at 120 ms.

## Tablet

The wide fixture uses the [iPad A16 layout](../../search-apple/README.md#ipad-a16-ipados-273) at 820 × 1180 CSS px and 2× scale. Search moves from the final tab to the trailing field. Focusing another control dismisses the editor and brings the tab row back.

| Check | Before | Revised |
| --- | ---: | ---: |
| Hit tests that found Back over the moving field or a hidden command during return | 96/96 | 0/96 |
| Early presses that dismissed Search | 48/48 | 0/48 |
| Successful Back presses at 130 ms | 12/12 | 12/12 |
| Escape during a held mouse or Space press returned focus to Search exactly once | 0/12 | 12/12 |
| Focus outside the dock stayed there after cancellation | 6/6 | 6/6 |

At 0, 8, 16 and 18 ms the field center still overlaps the 49 px Search slot. All 12 clicks and taps on the field at 16 ms now activate the editor. For the return from editing, the test probes Back and the first tab at 0, 8, 16, 24, 32 and 40 ms. It presses the tab at 16 ms and Back at 16 and 40 ms. No hidden command may dismiss Search or change the destination.

The [subsequent dismissal study](../dismissal/README.md) resolves the following difference between engines in this build. At 16 ms after dismissal, tapping the old slot put focus back in the nearby field in Chromium and WebKit in both directions. Both Firefox taps and all six mouse clicks left Search selected. At 40 ms all twelve inputs left Search selected. Check these taps with a finger and a trackpad on a physical iPad.

## Method

On December 28, 2026, the [packaged Web test](../../../../../site/scripts/test-tab-search.mjs) compared `glassloom-c26663e4a1cb37f6` and `glassloom-137cb786eb5075ca` on macOS 27.3.1 arm64. Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 ran in both reading directions. The test sets a controlled frame clock, uses the public controller to start each transition and dispatches Playwright mouse, emulated touch and keyboard input at the sampled positions. It checks the hit target separately from the resulting stage and destination. In the reports, `term` means the editor and `null` means no input or button at that position. Each Escape record includes the stage before release and the stage, focus and change list after release.

The [Rust hit test](../../../../../crates/glassloom/src/navigation/search.rs) gives the field priority when bounds overlap and excludes invisible commands. The [three SwiftUI phone traces](../../search-apple/repeats/README.md) supply timing and geometry for a normal expansion. All error summaries across 1,368 edge readings match the [earlier measurements](../trajectory.json). We have no paired native recording of a second press at these timestamps. These are browser behavior checks. Optical appearance, system keyboard timing, assistive input and physical display latency remain open.

Run the full test after installing the site browsers. Set `GLASSLOOM_WEB_PACKAGE` to an unpacked Web directory to test that build.

```sh
node site/scripts/test-tab-search.mjs --trajectory target/search-after.json
node site/scripts/test-search-modality.mjs
GLASSLOOM_WEB_PACKAGE=/path/to/previous/glassloom-web node site/scripts/test-tab-search.mjs --measure-routing target/search-before.json
```
