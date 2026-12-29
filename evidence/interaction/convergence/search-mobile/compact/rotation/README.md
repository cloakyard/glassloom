# Search with the landscape keyboard open

On December 29, 2026, the iPhone 17 simulator exposed a failure in Coastline. Portrait submission worked, but rotation left just 110 pt above the keyboard accessory. The first result began at y = 164 pt. Rotating the other way with the query intact moved the top of the field to y = −89 pt.

The [fixed page](../../../../../../ports/web/example/explore.html) now follows the visible viewport using the [shared keyboard calculation](../../../../../../ports/web/editing-viewport.mjs). When the available height falls below 260 CSS px, it hides the redundant heading while searching. There are two layouts.

- With a detached field, results use the free side of the row. They receive taps above the transparent part of the dock. Each side respects the display cutout.
- With a bottom dock, results scroll above the field and Close. Their buttons retain a minimum height of 44 CSS px.

An intermediate version centered the field and result but left part of the transparent dock in front. XCTest reported the row as hittable and the tap failed to dismiss the keyboard. The final test requires the destination to open.

| iPhone landscape | Earlier build | Revised build |
| --- | --- | --- |
| Field after the second turn | (584, −89), 280 × 44 pt | (532, 33), 280 × 44 pt |
| Lake Cove after the second turn | (217, 164), 440 × 51 pt | (62, 29), 367 × 52 pt |
| Bottom edge of result relative to keyboard accessory | 105 pt under | 29 pt clear |
| Captured screen | [Before](phone-before.webp) | [After](phone-after.webp) |

## What passed

Xcode 27.3 (27C47) on macOS 27.3.1 ran the [WKWebView test](../../../../../../reference/search-web/SearchRotationTests.swift) with the software keyboard on iOS and iPadOS 27.3. The app used the same HTML, JavaScript and shaders as the [preview archive](../../../../../performance/control-usage/README.md#web), module `glassloom-8106b9ff0ad6389b`.

1. Type **La** in portrait, rotate left and add **k**.
2. Return to portrait, add **e**, then rotate right. Check the exact query, keyboard and touch targets at every stop.
3. Tap **Lake Cove** in landscape, wait for the keyboard to close and verify the destination. Rotate to portrait and check Search and the title again.

The [iPhone](phone.json) and [iPad](pad.json) passed all six stages each. The 66 rectangles include the windows, Web views, keyboard and controls. The field and result matched across left and right, and across both portrait editing stops. All 28 tablet rectangles matched the earlier build. Repeating both rotations from the extracted ZIP after explicitly declaring all host orientations reproduced both JSON files byte for byte. [The tablet](pad-after.webp) retained the full-width layout.

The separate portrait runs submitted Lake Cove and passed the existing [SwiftUI geometry comparison](../../../../../../scripts/check-webkit-search). All 49 rectangles matched the earlier preview across 11 states. The resting pixels of Search matched on entry and return, with zero mean absolute RGB difference in both runs. [Older starts](../../README.md) sometimes captured the opaque fallback first. These two runs cannot establish a cold-start guarantee.

| Portrait | Bounds | Captured controls | Resting pixels |
| --- | --- | --- | --- |
| iPhone 17 | [25 rectangles](phone/frames.json) | [5 states](phone/controls.webp) | [186 × 186](phone/rest.json) |
| iPad A16 | [24 rectangles](pad/frames.json) | [6 states](pad/controls.webp) | [98 × 88](pad/rest.json) |

The [browser regression](../../../../../../site/scripts/test-coast-startup.mjs) exercised 667 and 874 CSS px widths in light and dark appearances in Chromium 161, Firefox 162 and WebKit 27.2. It injects a 110 px visual viewport, pans it by 121 px and checks both simultaneous and independent virtual keyboard overlays. It restores the full layout between keyboard modes, checks the hit target and scrolls to select Blue Point. This isolates event routing with the opaque renderer. The [story contrast check](../../../../../../site/scripts/test-coast-type.mjs) passed all 16 Chromium cases with a minimum measured ratio of 5.46 to 1. It samples story text separately from the search controls.

These results cover settled layout and interaction in a simulator host and browsers. Mobile Safari chrome, physical keyboards, VoiceOver announcements, finger motion and display timing still need observation. The landscape checks measure visibility, consistency and a successful action. Only the portrait checks compare geometry with the native SwiftUI reference.

## Repeat

Run from the repository root after installing the Web test dependencies. Use Xcode, XcodeGen and the 27.3 simulator runtime for the live runs. Each command creates a disposable device and removes it on exit. Stop VMs before running the simulators.

```sh
out=$(mktemp -d)
python3 scripts/package-web "$out/pkg" --preview
python3 -m zipfile -e "$out"/pkg/Glassloom-Web-*.zip "$out/web"
app="$out/web/glassloom-web"
for model in iPhone-17 iPad-A16; do
  python3 scripts/check-webkit-search "$app" "$model" "$out/$model" --rotate
  python3 scripts/check-webkit-search "$app" "$model" "$out/$model-portrait"
done
GLASSLOOM_WEB_PACKAGE="$app" node site/scripts/test-coast-startup.mjs
node site/scripts/test-coast-type.mjs "$app"
```

With Python and Pillow, replay the archived geometry, pixel comparisons and failure cases without Xcode.

```sh
python3 -m unittest scripts.test_webkit_search
```
