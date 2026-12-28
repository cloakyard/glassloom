# Tab item verification

The unit here is a named tab, its selection, focus and associated content. The [SwiftUI fixture](../../../reference/interaction/NavigationReference.swift) shows Library and Folders. The [keyboard reference](../../interaction/navigation/focus/keyboard-on/light/swiftui/folders.json) records the selected item separately from keyboard focus. The tests below support representative verification of individual items on macOS, Linux, Windows and Web. They leave the broader TabView feature set, device testing and full visual parity open.

| Platform | Evidence for the item | Remaining limits |
| --- | --- | --- |
| Linux | [Atlas](../../interaction/atlas/linux/results.json) on X11 and Wayland at 1× and 2× with software Vulkan. All 212 [AT-SPI observations](../../interaction/atlas/linux/wayland/2/observations.json) matched the names, visible order, selection and focus expected from the keys and clicks. 92 had the selected tab focused. | Software rendering. The recording predates the adaptive accent. |
| Web | The new [three-engine replay](after.json) checks keyboard, touch, mouse, accessible names, panel visibility and indicator movement. The earlier [Orca run](../../web/atlas-access.json) includes spoken labels on entry, selection, wrap and reversal in all three engines. | Emulated touch. The host supplies the unread count and accessible label. The speech recording predates this change. |
| Windows | [Navigation](../../interaction/navigation/windows/light/focus/observations.json) on Windows Server 2022 at 96 DPI. Across 13 steps per theme, the selected UI Automation tab matched SwiftUI. [Atlas](../../interaction/atlas/windows/results.json) shows the keyboard focus rim moving with the destination. | The grouped Atlas run records visible focus. Direct UI Automation focus on grouped items and Narrator speech remain open. |
| macOS | The [flat bar](#mac-accessibility) now exposes named items. SwiftUI and Glassloom matched all five selection and focus states. The [interruption tests](../../macos/inspection/tab-focus/README.md) also cover drag cancellation. | Check VoiceOver speech and grouped dock accessibility separately. |

## Mac accessibility

On December 28, 2026 an [external client](../../../reference/interaction/TabAX.swift) read both window trees on macOS 27.3.1 (26C91), 2×, light, M2 Max. The [old Glassloom view](mac/before/root.json) exposed its destination buttons but omitted both tabs. The client could not press Folders. The [repaired view](mac/gpui/root.json) and [SwiftUI](mac/swiftui/root.json) both expose a tab group containing Library and Folders as named radio buttons with selected values and AXPress actions.

Pressing Folders twice, Library and then Folders produced [three changes](mac/gpui/events.txt), matching [SwiftUI](mac/swiftui/events.txt). The client checked the selected item, the available destination buttons and window focus after each action. Reselection caused no extra callback. Focus remained on the window. With the 33 pt title bar accounted for, item centers differed by at most 3 pt horizontally and 0.5 pt vertically. Glassloom uses the actual 71 × 21 pt hit regions. SwiftUI reported 65 × 24 and 67 × 24 pt.

A separate [hidden AppKit test](../../../reference/interaction/TabPeerCheck.m) checked unequal widths, duplicate labels, Unicode, reordering, clipping, replacement and removal. A retained item followed its key across reorder and rejected presses after removal. The group let ordinary pointer hits through. The [pointer comparison](mac/pointer.json) found zero changed pixels across 34 before and after captures. Both appearances matched all 12 SwiftUI change events. This covers the flat bar at rest. Announcements, grouped dock accessibility and simultaneous VoiceOver and pointer gestures remain open.

## Holding Return

When the host moved focus to Saved in response to selecting Folders, repeating Return selected Saved without a second press. With flat tabs and the adaptive dock, this happened in all 12 [baseline sequences](before.json) and none of the [corrected sequences](after.json). All 12 subsequent deliberate presses selected Saved once.

The [replay](../../../site/scripts/test-tab-parity.mjs) ran on macOS 27.3.1 (26C91) with headless Chromium, Firefox and WebKit, light and dark, 390 × 844 CSS pixels at 2×. Versions are in the records. The dock also passed 84 state checks. These include roving focus, disabled selection recovery and skipping, mirrored navigation, reselection, tapping a nested badge, dragging and Escape. The indicator previewed Library during a drag while Saved retained its panel. Release committed Library. Cancelling the return drag restored the indicator without a callback.

## Keyboard focus and accessible selection

In the flat reference, switching to Folders, returning to Library, switching back and reselecting left keyboard focus on the window. The Windows recording matches this behavior. UI Automation still reports the two named TabItem children, selection and containing tab control. This check does not require a selected item to have keyboard focus.

For the grouped dock, the [input sequence](../../../ports/atlas.steps) clicks Route, then drives the selection with arrows, Home and End. The [focus border](../../../crates/glassloom/src/navigation/dock.rs) only appears on a chosen item while its focus handle is active and the lens is released. Compare [Route](../../interaction/atlas/windows/route.png), [Weather](../../interaction/atlas/windows/weather.png), [wrapping to Notes](../../interaction/atlas/windows/wrap.png) and [moving focus to the accessory](../../interaction/atlas/windows/inline.png).

In each of the six desktop recordings, the grader checks the top and bottom 3 pt of the border separately, away from the label and accessory. Both edges must span the expected item within 2 pt of its width and center. All 23 expected rims per run appeared, including 10 keyboard moves. All 30 other frames per run kept the selection without the focus rim. The Linux AT-SPI focus record independently agrees in all 212 states. This checks the historical Glassloom focus cue. Its color and geometry are independent of the SwiftUI comparison.

## Appearance and motion

The flat comparison uses the macOS 27.2.1 (26B131) SwiftUI pointer recordings at 2× in both appearances. Across 204 navigation states in six desktop configurations, the largest tab fill sample error was 1/255. These are interior samples away from text. The separate [Atlas study](../../interaction/atlas/README.md) checks the painted selection in 318 grouped states, including hide, restore and reorder. Its macOS 26.7.3 run at 1× with reduced motion and transparency is historical implementation coverage only.

To measure item travel, subtract the settled fill before each switch from the fill after it in a 2 pt strip above the labels. The centers of the longest darkening and brightening runs give the departure and arrival positions. Across 36 forward, reverse and return switches in both appearances, the direction always matched SwiftUI. Reselecting preserved the strip in all runs.

| Desktop | Measured travel | Largest difference from SwiftUI |
| --- | ---: | ---: |
| SwiftUI | 72.75 pt | — |
| Windows | 71 pt | 1.75 pt |
| Linux | 72–72.5 pt | 0.75 pt |
| macOS | 70.5–71 pt | 2.25 pt |

These pointer recordings measure endpoints only. In-flight drag response, overshoot, settling time and refresh cadence on Windows and Linux still need separate TabView recordings.

The grader recomputes [SwiftUI press errors](../../interaction/apple-27/tabs/README.md) against the archived WebKit implementation on iPhone 17 and iPad (A16) Simulator, iOS and iPadOS 27.3 (24C64), light and dark, XCTest touch. Mean absolute center error fell from 5.076 to 3.680 pt on the phone and 5.951 to 3.788 pt on the tablet. Width errors stayed at 1.454 and 2.970 pt. The study used 181/183 and 179/180 observations respectively, excluding three ambiguous rims. These earlier measurements give motion context. The new keyboard fix makes no timing claim. The [desktop replay](../../interaction/convergence/desktop/README.md) compares Rust model bounds across input modes and leaves actual display timing open.

## Repeat the checks

Run the [grader](../../../scripts/verify-tab-parity.py) from the checkout with the navigation and Atlas Python dependencies. The live check requires the site's installed dependencies and Playwright browsers. It bundles the source in memory.

```sh
python3 scripts/verify-tab-parity.py
mkdir -p target/review-tabs
node site/scripts/test-tab-parity.mjs > target/review-tabs/live.json
python3 scripts/verify-tab-parity.py --web target/review-tabs/live.json
```

To reproduce the failing sequence with the original sources, extract the baseline into a separate directory.

```sh
mkdir -p target/review-tabs/before
git archive 1818fafa2 ports/web shaders | tar -x -C target/review-tabs/before
node site/scripts/test-tab-parity.mjs target/review-tabs/before/ports/web --baseline
```


On a Mac with Accessibility access, run the two external checks separately. Each prints its output folder. Use the corresponding subdirectories as arguments to the [grader](../../../scripts/verify-tab-access.py) for a fresh comparison. Without arguments it grades the saved observations.

```sh
scripts/prepare
cargo build --locked -p glassloom --example navigation
scripts/check-tab-access --swiftui
scripts/check-tab-access "${CARGO_TARGET_DIR:-target}/debug/examples/navigation"
scripts/check-tab-access --peer
python3 scripts/verify-tab-access.py
```

Pass `--swiftui <reference-folder>/swiftui --gpui <example-folder>/gpui` to compare fresh observations on the same OS build. Run `scripts/compare-navigation` to compare pointer behavior in light and dark.
