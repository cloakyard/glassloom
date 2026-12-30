# Calendar help on Mac and Web

**Partial.** The [SwiftUI HelpLink](../../../reference/interaction/HelpReference.swift) and the [Glassloom Almanac](../../../crates/glassloom/examples/almanac/scene.rs) now expose the same 24 × 24 pt desktop button. Glassloom previously measured 28 × 28 pt. Setting `GlassControlPresentation::Touch` reserves a 44 × 44 pt button in the same toolbar. The profile sets the face diameter, circular hit region and accessible bounds together.

On December 30, 2026, two [Mac replays](../../../reference/interaction/HelpReplay.swift) produced identical traces on the built-in 2× display of an Apple M2 Max running macOS 27.3.1 (26C91) with Xcode 27.3. Each replay opened and dismissed help four times in each layout, waiting 360 ms after each input.

1. Use AXPress on Calendar help twice, then on Done. The second Help request calls the action again and leaves the panel open. Done retains focus in Glassloom.
2. Click the center of Help with a synthetic Quartz pointer and press Escape.
3. Click Help 3 pt from its leading edge and click Done at three quarters of its width.
4. Click the center of Help twice. The second click dismisses the panel without calling the opener again.

| Observation | [SwiftUI](swiftui.json) | [Desktop](glassloom.json) | [Touch layout](glassloom-touch.json) |
| --- | --- | --- | --- |
| Help accessibility frame | 24 × 24 pt | 24 × 24 pt | 44 × 44 pt |
| Help action count after all four cycles | 5 | 5 | 5 |
| Center hit while open | Help | Help | Help |
| Focus while open | Window | Done | Done |
| Focus after dismissal | Window | Help | Help |

At each of ten checkpoints, the driver probed the center and points 1 pt inside and outside the four edges. All three layouts identified Help at the center and all four interior points, even with the panel open. None identified Help outside. The adjacent Desktop toggle in both Glassloom layouts was reachable at all five closed checkpoints. While the panel was open, its center returned the window.

The [SwiftUI](swiftui.log), [Glassloom Desktop](glassloom.log) and [Glassloom Touch](glassloom-touch.log) action traces agree. The three opening clicks and both AXPress requests each fired once. The final dismissal click fired no action. SwiftUI reported the window as focused throughout. Glassloom explicitly moves focus to Done and restores it to Help for keyboard operation.

## A partly covered opener

A separate [Almanac fixture](../../../crates/glassloom/examples/almanac/scene.rs) painted an opaque sibling over the leading half of Help, below the popover backdrop. Before opening, while open and after pressing Done, the driver probed both halves 3 pt from the button edges. The [previous result](before/glassloom-covered.json) exposed the covered half while open. In the [corrected result](glassloom-covered.json), the covered half returned the window at all three checkpoints. The visible half always returned Calendar help. AXPress opened the panel once and Done restored focus. Both full replays produced identical results.

The [popover](../../../crates/glassloom/src/popover.rs) records the ID of its own blocking hitbox and the clipped anchor bounds. If ordinary accessibility hit testing misses, the [button peer](../../../crates/glassloom/src/button_access.rs) checks the window, opener focus handle and anchor point. The [AppKit renderer check](../../../patches/gpui-0.2.2-mac-popover-hit.patch) then walks the painted hitboxes front to back. It must cross exactly that backdrop and reach the original button. Another blocking layer above or below the backdrop stops the search. Pointer input still dismisses the popover.

This replay covers a single popover, a partly occluded anchor and a visible sibling. It does not exercise a second overlay above the popover, live anchor scrolling or opening the panel in two windows at once.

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
python3 scripts/test_help_routing.py
```
