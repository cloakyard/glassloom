# Tablet Search after the browser drops focus

A native input can lose focus as soon as the host disables it. The browser reports a null destination and starts the next Tab outside Search. The [earlier ARIA check](../../interaction/convergence/search-web/disabled-exit/README.md) covered a field that retained focus until Tab. In the native case the controller missed the exit and left every tab inert.

The [Search controller](../../../ports/web/tab-search.mjs) now returns to the selected Search destination when an unavailable field loses focus on a wide bar. It keeps a host's inert setting during the return and leaves keyboard focus to the browser. A blur alone can mean the window temporarily lost focus, so it leaves a usable editor in place.

## Results

On December 29, 2026 the [previous package](before.jsonl) `glassloom-77803f1d6ba1a94d` from `eccc1344e` passed 12 of 48 sequences. The [revised package](after.jsonl) `glassloom-822f076d84f558cd` passed all 48.

| Host action | Previous passes | Revised passes |
| --- | ---: | ---: |
| Disable the input or its fieldset | 0/12 | 12/12 |
| Hide the input or its field container | 0/12 | 12/12 |
| Make the input or its fieldset inert | 0/12 | 12/12 |
| Mark the input as disabled through ARIA, then Tab | 6/6 | 6/6 |
| Blur and refocus a usable input, then Tab | 6/6 | 6/6 |

All 36 native interruptions delivered a null focus destination. After recovery, Tab reached Back in 16 cases and the following text field in 20, depending on the browser and which controls were available. The query remained “Lake”. Calling `focus()` while blocked did not reopen the editor. After restoring availability, tapping Map selected it exactly once.

The [replay](../../../site/scripts/test-search-focus-loss.mjs) used the packaged dock and Search controls on macOS 27.3.1 (26C91), Apple M2 Max. Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 ran headless at 820 × 1180 CSS px and 2×. Playwright supplied touch taps and keyboard input. The test paired light appearance with left-to-right layout and standard motion, then dark appearance with right-to-left layout and reduced motion. The [SwiftUI reference](../../interaction/convergence/search-apple/README.md) documents the separate selection and editing stages. This regression measures Web interaction only. Physical touch, dictation, spoken feedback, pixels and presentation times remain unverified.

## iPad software keyboard

Xcode 27.3 ran the [two XCTest paths](../../../reference/search-web/DisabledExitTests.swift) in a fresh iPad (A16) simulator on iPadOS 27.3, with WebGL 2 in WKWebView. The [host](../../../reference/search-web/DisabledExit.swift) served the extracted archive `715f3d12151f` unchanged. It changed the field’s availability after a trusted input event entered `77`.

- [Native disablement](ipad/native-exit.json) produced a trusted focus loss with no destination. The keyboard dismissed, Search contracted and a direct tap on Route opened North Pier. No outside tap was needed.
- [ARIA disablement](ipad/exit.json) kept the keyboard open until XCTest tapped outside. Route then opened on the next tap.

Both tests saw Search expand from 44 to 280 pt and return to its original width and horizontal position within 1 pt. Both retained the query and restored destination interaction. These are simulated touches. Physical input, VoiceOver announcements and the time the frames reached the display remain unverified.

Run `scripts/check-webkit-disabled-exit PATH_TO_EXTRACTED_GLASSLOOM_WEB NEW_OUTPUT_DIRECTORY` on a Mac with XcodeGen and the simulator runtime. To verify both saved traces offline, run `python3 scripts/check-webkit-disabled-exit --check-recorded`.

## Reproduce

From the repository root, run `node site/scripts/test-search-focus-loss.mjs` with the site dependencies and Playwright browsers installed. Set `GLASSLOOM_WEB_PACKAGE` to the root of an extracted Web distribution to skip the temporary build. The same package also passed `test-tab-search.mjs`, `test-search-disabled-exit.mjs` and `test-search-modality.mjs` under `site/scripts/`.

The report records Search stage, focused element ID and tab bar inertness in `lost` after the host action and in `exit` after Tab. An empty ID means no named control had focus. The `locked` check requires the host setting to survive and Search to stay selected after a blocked attempt to refocus. The blur control instead checks the selected state after Tab.
