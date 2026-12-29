# Sidebar outlines, disclosures and badges on macOS

[Results](results.json) · [Light trace](light/sidebar/states.json) · [Dark trace](dark/sidebar/states.json) · [Earlier accessibility values](light/sidebar/before.json)

The Mac sidebar painted unread counts but its AppKit rows returned no value for them. The [outline peer](../../../../crates/glassloom/src/outline_access.m) now exposes the count separately from the row name. Updating Inbox from 12 to [zero](light/sidebar/zero.png), then [999](light/sidebar/large.png) and back to 12 keeps its name, selection and peer identity. Zero removes both the painted count and its accessibility value. The sidebar image changed only within the count area.

The peer now sends expansion, collapse and value notifications after installing the updated row list. Repeating Right on an open branch sends no duplicate event. A [test bridge](../../../../reference/interaction/SidebarEvents.m) recorded the calls and forwarded them to AppKit. Across both appearances it observed 46 disclosure notifications and six value changes. VoiceOver speech remains unverified.

## What matched

On December 29, 2026 a hidden 2× Metal window on an Apple M2 Max running [macOS 27.3.1 with Xcode 27.3](host.txt) rendered 150 states. The [recorder](../../../../reference/interaction/SidebarReplay.rs) sent GPUI pointer and key events, held and released the disclosure, and invoked the mounted AppKit rows. The app received an in-process activation signal. The desktop kept its existing focus. Each replay ran once in light mode and once in dark mode.

| Study | States per appearance | Comparison |
| --- | ---: | --- |
| [Public sidebar](../../../../crates/glassloom/examples/sidebar/scene.rs), 520 × 352 pt | 44 | All 20 [SwiftUI states](../../../performance/sidebar-keys/appearance/sidebar/light/swiftui/state.txt) matched selection and row positions, including four states with a hidden selected descendant. The remaining 24 checked count changes, AppKit actions, hiding and restoring a subtree, press and release, and inserting, moving and deleting a selected item. |
| [Short sidebar](light/sidebar-scroll/states.json), 520 × 215 pt | 12 | Selection edges and the centers of 63 visible markers matched the [SwiftUI run](../../../interaction/sidebar/scroll-215/light/swiftui/state.txt). The clipped top of the Inbox icon differed by 0.5 pt at each horizontal edge. |
| [Six levels](dark/deep/states.json), 520 × 192 pt | 19 | Moving to the [leaf](dark/deep/leaf.png), its root sibling and back to its ancestor matched all selected positions and 95 marker rectangles from the [native outline](../../disclosure/swiftui/dark/state.txt). |

The [SwiftUI reference](../../../../reference/interaction/SidebarReference.swift) used active 2× windows with standard contrast, transparency and motion. The full and six-level studies used macOS 27.3.1. The short reference used macOS 27.2.1 in light mode. For the short dark run the comparison covers native light geometry and dark selection colors sampled from the full dark reference.

- Across 832 row observations the verifier checked names, values, levels, branch state, retained identity, bounds, focus and selection. The 40 offscreen observations required empty bounds. Hiding the selected descendant retains its model ID, clears the visible selection and moves accessibility focus to the outline. Reopening restores the selected row.
- Fifteen pairs per appearance reached identical sidebar pixels through different inputs. Holding Local open, releasing and using the Right key all produced the same expanded image. The native comparison covers settled sidebar states. It does not measure chevron timing, the standalone [Web disclosure animation](../../disclosure/README.md), interrupted gestures or presentation latency.
- The largest heading center difference was 0.25 pt and the largest badge edge difference was 0.5 pt. The lowest measured glyph core contrast was 4.53∶1 on a selected row and 4.86∶1 on an unselected row. The verifier checks the darkest or lightest painted core over the nearby row fill.
- Replaying both appearances after the AppKit change preserved all 150 recorded images byte for byte. Identical frames within each run share one PNG. Physical keys, trackpad inertia, assistive speech, enlarged text and alternate display scales remain open here.

## Reproduce

Run the saved comparison and regression tests from the repository root with Python 3, Pillow and NumPy.

```sh
python3 scripts/verify-desktop-sidebar.py | diff -u evidence/verification/sidebar/mac/results.json -
python3 -m unittest scripts.test_desktop_sidebar
```

To record new frames, use a prepared Rust workspace, Xcode, a 2× Mac display and a new output directory.

```sh
python3 scripts/verify-desktop-sidebar.py --capture target/sidebar-replay
python3 scripts/verify-desktop-sidebar.py --captures target/sidebar-replay
```
