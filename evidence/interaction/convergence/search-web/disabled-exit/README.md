# Leaving Search after it becomes disabled

On December 28, 2026 the [tablet regression test](../../../../../site/scripts/test-search-disabled-exit.mjs) exercised the packaged Coastline page on macOS 27.3.1 arm64. Playwright supplied an outside touch or Tab to a second input at 820 × 1180 CSS pixels, scale 2. Each gesture ran with normal and reduced motion in Chromium, Firefox and WebKit. Rendering used the opaque fallback.

The app sets `aria-disabled="true"` on the query after editing “Lake”. On `glassloom-701296aa32c85c62` focus left the field in every trial, but the editor stayed expanded and all destination tabs remained inert. The entry guard had blocked the transition back to the Search destination. The [baseline probe](before.jsonl) recorded the state on exit and reset with Escape between trials.

On `glassloom-9e7db5cce352ba29` all [12 exits](after.jsonl) restored the tabs once the editor settled. The test checks that the query survives, Tab preserves focus on the external input, disabled Search refuses re-entry and Route responds to touch. An empty focus value records no active element ID. No physical tablet, assistive input, glass pixels or SwiftUI timing comparison was verified here.

Run `node site/scripts/test-search-disabled-exit.mjs` from the repository root. Set `GLASSLOOM_WEB_PACKAGE` to an extracted Web package to skip the temporary build.

## iPadOS 27.3 simulator

The [iPad test](../../../../../reference/search-web/DisabledExitTests.swift) used Xcode 27.3 on macOS 27.3.1 and an iPad (A16) simulator in portrait. XCUITest tapped Search and Find places and entered `77` with the software keyboard visible. A [WKWebView script](../../../../../reference/search-web/DisabledExit.swift) disabled the input on its trusted input event. The packaged Coastline page and modules stayed unchanged.

On `glassloom-701296aa32c85c62`, a tap in the middle of the artwork dismissed the keyboard. Route stayed absent for five seconds and the disabled field remained 280 points wide. The [XCTest log excerpt](ipad-before.txt) shows the failure at the Route existence check. Local paths, process IDs and object addresses are omitted.

Two fresh simulators running `glassloom-9e7db5cce352ba29` produced identical [WebGL 2 traces](ipad-after.json). Both runs restored the field from 280 to 44 points, its width before editing. The query stayed intact and Route accepted a tap while Search remained disabled.

The `live` count records marked glass elements. The `taps` array records primary touch pointer events at the listed DOM targets. WKWebView did not report a pointer down directly on the field in either run. The test verifies that step through the [XCUITest tap](ipad-after.txt), keyboard appearance and the trusted text edit. These observations cover simulator touch and settled geometry. Physical input, visual matching and frame timing remain unverified.

With XcodeGen and the iOS 27.3 simulator runtime installed, run the following from the repository root. The runner deletes its simulator and build products and leaves the test log and report in a new directory.

```sh
python3 scripts/check-webkit-disabled-exit /path/to/glassloom-web /path/to/new-output
```
