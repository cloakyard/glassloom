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

### Reopening during the return animation

A [second XCTest sequence](../../../../../reference/search-web/MenuRapidTests.swift) exercised the same revised package on an iPad A16 simulator with iPadOS 27.3, Xcode 27.3 and macOS 27.3.1. It used fixed screen coordinates so a tap could land on whichever control was visible when the finger came down. The [rapid trace](ipad-rapid.json) records the trigger centre, trusted events and the observed state at each contact. Each `press` entry contains time in milliseconds, x, y, whether the trigger is covered, whether the return layer exists, and whether the menu is open.

| Gesture | Document | Closed shadow root |
| --- | --- | --- |
| Tap Lake, reopen, tap outside | Reopened after 491 and 363 ms | Reopened after 294 and 299 ms |
| Hold the trigger and drag to Lake | Committed once | Committed once |
| Double-tap Coast over the trigger | No command in three trials | No command in three trials |

Intervals run from the Lake click to the next trigger press on the page clock. The two fastest presses landed while the return layer still existed. Neither produced an extra command. Each drag held contact for 1,250 ms in total. The menu consumed the touch end and prevented a second activation.

For all six double taps, the second contact began in the same recorded millisecond that the first lifted. Both landed on Coast while the menu was still open. Neither contact delivered a trusted click to the menu. The subsequent outside tap dismissed it. This differs from the earlier single reopening miss, where the press reached the trigger.

### Does row touch handling change the result?

A [paired comparison](ipad-actions.json) repeated the double taps six times in each tree. The fixture alternated the packaged row rule and an isolated `touch-action: manipulation` override in A/B/B/A/A/B order. The parent menu kept `pinch-zoom`. Each pair records the computed row and parent styles, viewport scale at contact and resize, and clicks reaching window capture.

The viewport remained at scale 1. Neither the six default pairs nor the five pairs that reached a row with `manipulation` sent a row click to the window. Both touches ended without a prevented default in those eleven pairs. The trace provides no evidence of actual viewport zoom. It cannot establish which system gesture recognizer handled the contacts. Synthesizing a second activation or changing the production row style would risk interfering with cancellation and scrolling.

The remaining pair missed the opener itself. In the document, 375 ms after the outside press, a 66 ms tap reached the trigger. Both trigger measurements were 120 × 46 pt at (24, 90). No return layer was present. The touch end was marked prevented and no click followed. Neither contact of the subsequent double tap reached a row, so this pair is excluded from the style comparison.

### Following a touch through release

The [listener probe](../../../../../reference/search-web/MenuReleaseTrace.mjs) wraps registration and dispatch in the disposable page only. The [release trace](ipad-release.json) adds eight consecutive open and outside-dismiss cycles per tree before repeating the rapid sequence. In 48 in-menu contacts, the following outcomes were observed.

| Contact | Count | Guard at window capture of the touch end | Outcome |
| --- | ---: | --- | --- |
| Single trigger or Lake tap | 34 | Disarmed | 34 trusted clicks |
| Double taps on Coast | 12 contacts | Disarmed | No click, all ended unprevented |
| Hold and drag to Lake | 2 | Armed | One command per drag, no extra click |

Each contact installed one passive touch-start listener. It attached a non-passive capture listener to that target for the release. The two menu instances had separate owner signals. Only the two drag guards received touch ends. Each disarmed itself and called `preventDefault` in `contact.mjs` at line 505. Window capture observed both releases as unprevented and window bubble observed both as prevented. No contact dispatched a guard after it was disarmed. The other touch listeners recorded on the two sections were passive fixture observers.

A [repeat of the style comparison](ipad-release-actions.json) caught a late callback. The second contact on Coast in document pair 2 released at 4,560 ms. WebKit had a single capture listener for that release, with listener ID 35 and combined signal 33 from menu owner 8 and guard 34. The page disarmed guard 34 **before** window capture. Window capture saw an uncancelled event. Listener 35 then ran, disarmed 34 again, and called `preventDefault` from the same contact code as a drag. Window bubble saw a prevented event. No second copy of the menu or document-level cancellation was needed.

The startup style in `triggerStyle` was sampled before the linked sheet took effect. In the repeat, `contactStyle` reports the timestamp, target, computed touch action, user selection and WebKit user selection on each press. Both triggers used `pinch-zoom`, `auto` and `text`. Coast used `auto` or `manipulation`, `auto` and `none`. All 12 trigger taps opened their menus. This late callback explains a cancelled release on a row. Neither earlier missed trigger tap captured listener dispatch, so its cause remains open. Even the unprevented double taps yielded no row clicks.

The [shared release listener](../../../../../ports/web/contact.mjs) now checks the originating guard and optional owner before consuming a touch end. It still allows a hold or drag to block a duplicate click after pointer tracking finishes. A [deterministic test](../../../../../site/scripts/test-menu-release.mjs) retains a registered callback and deliberately delivers it late. The earlier package failed the tap assertion. The revised source passed the tap, menu teardown, cancellation, unrelated finger, retained drag and duplicate delivery cases.

### Replaying the revised package

The [same iPadOS 27.3 sequence](ipad-release-fixed.json) against the extracted `glassloom-df434f24b459bba6` package caught the late callback again. In document pair 2, listener 35 ran after guard 34 had disarmed, this time at a touch-end timestamp of 4,520 ms. The callback returned without cancelling the event. All 36 recorded menu contacts reached window bubble unprevented. The deterministic test also passed against this package.

All 12 initial trigger taps opened a menu. Eleven double taps left it open without delivering a row click. On document pair 6, the first contact chose Coast once. The next contact landed on the exposed trigger while the return layer was still present, reopened the menu and the outside tap closed it. We do not attribute that one selection to the fix. The repeat verifies the outcome of late delivery in pair 2. Reliable command activation from double taps and the causes of both isolated trigger misses remain unverified. These simulator runs used XCTest input, with neither physical devices nor a direct SwiftUI animation comparison.

The stress modes capture input for diagnosis. The archived check verifies the observations above, including failures. It does not require a new build to reproduce a missed tap. Run each mode against an extracted Web package and a fresh output directory.

```sh
python3 scripts/check-webkit-menu-shadow /path/to/glassloom-web /path/to/rapid --model iPad-A16 --rapid
python3 scripts/check-webkit-menu-shadow /path/to/glassloom-web /path/to/styles --model iPad-A16 --compare-actions
python3 scripts/check-webkit-menu-shadow /path/to/glassloom-web /path/to/releases --model iPad-A16 --probe-release
python3 scripts/check-webkit-menu-shadow /path/to/glassloom-web /path/to/paired --model iPad-A16 --probe-release --compare-actions
python3 scripts/check-webkit-menu-shadow --check-recorded
GLASSLOOM_WEB_PACKAGE=/path/to/glassloom-web node site/scripts/test-menu-release.mjs
```
