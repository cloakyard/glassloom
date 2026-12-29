# Calendar help on Mac and Web

**Partial.** On December 30, 2026, [SwiftUI HelpLink](../../../reference/interaction/HelpReference.swift) and the [Glassloom Almanac](../../../crates/glassloom/examples/almanac/scene.rs) opened the local help action three times each. On the built-in 2× display of an Apple M2 Max running macOS 27.3.1 (26C91) with Xcode 27.3, two runs returned identical traces.

The [Mac replay](../../../reference/interaction/HelpReplay.swift) queried each app's accessibility tree for a single enabled button named Calendar help. It performed AXPress on Help and Done, clicked Help with a synthetic Quartz pointer and pressed Escape, then clicked Help again and performed AXPress on Done. All seven checkpoints per host agreed on whether Done was available. Each observation waited 360 ms after input.

| Observation | [SwiftUI](swiftui.json) | [Glassloom](glassloom.json) |
| --- | --- | --- |
| Help button | 24 × 24 pt | 28 × 28 pt |
| Accessibility hit at the button center, both clicks | Calendar help button | Almanac window |
| Reported focus while open | Almanac window | Done button |
| Reported focus after dismissal | Almanac window | Calendar help button |

The [SwiftUI action log](swiftui.log) recorded one activation per opening. Glassloom's visible button received the click, but point-based accessibility navigation still has a different destination. During an earlier trial the driver also stopped before clicking Done because it could not verify ownership at that point. AXPress worked. Mouse dismissal on that button remains unverified.

## Web

The [public Web module](web.json) ran in Chromium, WebKit and Firefox on the same Mac. Playwright used a 688 × 484 desktop viewport and a 390 × 844 touch-enabled viewport. All 18 sequences opened the named dialog, focused Done, dismissed exactly once and restored focus to Calendar help. Enter, Space, Escape and click or tap were covered. The opener measured 28 × 28 CSS pixels on desktop and 44 × 44 with touch. Destroying the control restored the original Help label.

These checks cover the local action. External URL destinations, macOS Help Book anchors, physical input and speech remain open.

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
