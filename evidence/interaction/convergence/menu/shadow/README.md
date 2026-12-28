# Command menus in shadow roots

On December 28, 2026 the [browser test](../../../../../site/scripts/test-menu-shadow.mjs) exercised `mountCommands` on macOS 27.3.1 arm64 using Playwright touch and keyboard input. It ran Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 at 402 × 874 and 820 × 1180 CSS pixels with ordinary and reduced motion. The nested fixture mounts an open root inside a closed root before connecting the host to the document.

Each trial taps Places and selects Lake if the menu stays open. The test then focuses Places, presses Down twice and presses Enter. The expected keyboard path is Coast followed by Lake. A successful trial invokes Lake exactly twice and restores focus to Places.

| Menu location | [Earlier build](before.jsonl) | [Revised build](after.jsonl) |
| --- | --- | --- |
| Document | 12/12 | 12/12 |
| Open shadow root | 0/12 | 12/12 |
| Closed shadow root | 0/12 | 12/12 |
| Nested roots | 0/12 | 12/12 |

On `glassloom-9e7db5cce352ba29`, focus entering the touch menu looked like a departure to the document listener. It saw the host and immediately closed the menu. Keyboard navigation also read the host as the focused item, so the second Down stayed on Coast and Enter ran the wrong command.

On `glassloom-7e4ddfcf2a56e187`, commands read focus inside their own tree and detect departures at each host boundary. Every trial also checked that Escape restores a previously focused editor after programmatic opening, that moving focus to the editor closes the menu, and that a tap outside the host closes it. Nested cases checked focus on a sibling in the outer root. The existing [ownership](../../../../../site/scripts/test-menu-ownership.mjs) and [interruption](../../../../../site/scripts/test-menu-interruptions.mjs) suites passed on the revised package.

Run `node site/scripts/test-menu-shadow.mjs` from the repository root. Set `GLASSLOOM_WEB_PACKAGE` to an extracted package for a release check. Pass `--baseline` to log the two selection attempts on an earlier build without enforcing the revised behavior. The JSON lines record touch opening, the chosen row, keyboard focus after each Down and final command order. This test covers menu interaction. Physical input, assistive technology and visual or timing comparisons with SwiftUI remain unverified.

## Touch in WKWebView on iOS and iPadOS 27.3

On the same Mac with Xcode 27.3, [XCUITest](../../../../../reference/search-web/MenuShadowTests.swift) exercised the [packaged command menus](../../../../../reference/search-web/MenuShadow.html) in portrait. It tapped the trigger, selected Lake, reopened the menu and tapped outside it. The runner checks the ordered primary touch events, the two expand and collapse cycles, one invocation and the row dimensions reported by WebKit and XCTest.

The [iPhone 17 trace](iphone.json) shows 230 × 44 pt rows in both the document and a closed shadow root. The [iPad A16 replay](ipad.json) measured 212 × 44 pt in both locations. On each simulator, a tap on the previous build’s closed-root trigger opened and closed the menu before Lake could be selected.

In the [first iPad run](ipad-missed.json), the document menu received a second trusted trigger press after selecting Lake but never reopened. The initial probe stopped before reaching the shadow menu and recorded only pointer downs and state changes. We added event tracing and repeated the same gesture. The second tap started 1.48 s after the Lake tap in both XCTest logs. The replay passed. The nested event arrays contain event type, time in milliseconds and target, plus a marker for prevented events. Bounds entries record the time and rectangle returned to the menu by each existing trigger measurement. Event timestamps and layout read times refer to different steps in dispatch.

The [six-cycle repeat](ipad-repeat.json) also passed. Across seven instrumented document cycles, all 14 trigger contacts received a touch end and click. All 70 trigger measurements were identical. The first missed reopening remains unresolved. Without the release events from that attempt we cannot tell whether WebKit delivered a click or Glassloom rejected a press.

XCTest exposed the triggers as Other and the Lake row as Button. The runner locates controls by label and taps the trigger centre. An earlier iPhone attempt tapped the previous build first and then failed to expose Lake in the document menu. The recorded runs exercise both current menus before the archived one. Switching immediately from a self-dismissing old menu to the new module remains unverified. No physical touch, VoiceOver, keyboard, pixel or frame timing comparison was performed in these simulator runs.

Use `python3 scripts/check-webkit-menu-shadow --check-recorded` to validate the three completed replays and the missed tap without starting a simulator. With XcodeGen and the 27.3 simulator runtime installed, run the following from the repository root to collect new data. The runner deletes each simulator before creating the next. Omit `--baseline` to check just the current package.

```sh
python3 scripts/check-webkit-menu-shadow /path/to/glassloom-web /path/to/new-output --baseline /path/to/earlier-web
python3 scripts/check-webkit-menu-shadow /path/to/glassloom-web /path/to/repeat-output --baseline /path/to/earlier-web --model iPad-A16 --repeat
```
