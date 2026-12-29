# Calendar help on Mac and Web

**Partial.** The [SwiftUI HelpLink](../../../reference/interaction/HelpReference.swift) and the [Glassloom Almanac](../../../crates/glassloom/examples/almanac/scene.rs) now expose the same 24 × 24 pt desktop button. Glassloom previously measured 28 × 28 pt. Setting `GlassControlPresentation::Touch` reserves a 44 × 44 pt button in the same toolbar. The profile sets the face diameter, circular hit region and accessible bounds together.

On December 30, 2026, two [Mac replays](../../../reference/interaction/HelpReplay.swift) produced identical traces on the built-in 2× display of an Apple M2 Max running macOS 27.3.1 (26C91) with Xcode 27.3. Each replay opened and dismissed help three times in each layout, waiting 360 ms after each input.

1. Use AXPress on Calendar help and Done.
2. Click the center of Help with a synthetic Quartz pointer and press Escape.
3. Click Help 3 pt from its leading edge and click Done at three quarters of its width.

| Observation | [SwiftUI](swiftui.json) | [Desktop](glassloom.json) | [Touch layout](glassloom-touch.json) |
| --- | --- | --- | --- |
| Help accessibility frame | 24 × 24 pt | 24 × 24 pt | 44 × 44 pt |
| Help clicks that opened the popover | 2/2 | 2/2 | 2/2 |
| Center hit while open | Help | Window | Window |
| Focus while open | Window | Done | Done |
| Focus after dismissal | Window | Help | Help |

At each of the seven checkpoints, the driver probed 1 pt inside and 1 pt outside the left, right, top and bottom edges through the app’s accessibility tree. All three layouts identified Help at all four inside points when unobstructed and never returned it outside. While open, SwiftUI continued to expose the opener at the center and all four inside points. Glassloom’s overlay blocked those hits in both layouts. This difference still needs review.

The [SwiftUI action log](swiftui.log) recorded one activation per opening. [Before the accessibility fix](before/glassloom.json), the same Help action worked but accessibility hit queries returned the window. The [macOS patch](../../../patches/gpui-0.2.2-mac-accessibility-hit.patch) checks direct button peers against GPUI’s most recently rendered hitboxes. Ordinary mouse routing stays on the GPUI view.

## Web

The [public Web module](web.json) ran in Chromium, WebKit and Firefox on the same Mac. Playwright measured 24 × 24 CSS pixels at 688 × 484 with a fine pointer and 44 × 44 at 390 × 844 with touch enabled. All 18 sequences opened the named dialog, focused Done, dismissed once and restored focus to Calendar help. Enter, Space, Escape and click or tap were covered. Destroying the control restored the original Help label. [Guide navigation](../help-web/README.md) used the same build.

The Mac touch layout was tested by AXPress, pointer and keyboard. Physical touch, spoken announcements, native desktop guide destinations and macOS Help Book anchors remain open.

## Repeat

Run `python3 scripts/verify-help-routing.py` to regrade the recorded observations. The following fresh replay requires [prepared dependencies](../../../docs/integration.md), macOS Accessibility permission, an uninterrupted foreground session and the path to an extracted Glassloom Web package.

```sh
cargo build --locked -p glassloom --example almanac
out=$(mktemp -d)
swiftc -parse-as-library reference/interaction/HelpReference.swift -o "$out/reference"
swiftc reference/interaction/HelpReplay.swift -o "$out/replay"
"$out/replay" "$out/reference" "${CARGO_TARGET_DIR:-target}/debug/examples/almanac" "$out/mac"
node site/scripts/test-help-routing.mjs "$GLASSLOOM_WEB_PACKAGE" "$out/web.json"
python3 scripts/verify-help-routing.py --mac "$out/mac" --web "$out/web.json"
```
