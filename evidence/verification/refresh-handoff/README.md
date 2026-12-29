# Pull to refresh through the last progress update

Pull 90 CSS px down from the top of a scroll pane. When the progress bar clears, the application closes the view. Previously the old controller still called `refresh()` on a destroyed view. In a separate Chromium touch test, even an ordinary pull failed. The browser sent Touch Events but had no `window.ontouchstart` property. The controller followed the pointer stream, which the browser cancelled before release.

The [controller](../../../ports/web/refresh.mjs) keeps the original gesture observer through the last progress sample and the reset to zero. It rechecks ownership and availability after both callbacks and clears progress only once. Scrolling a nested pane away from the top cancels the hold even if the pane returns before release. Touch detection now also covers the tested Chromium configuration. The controller claims only a downward pull, leaving an upward swipe available for native scrolling.

For the opt-in elastic mode, see [starting a refresh during a pull](response/README.md).

## Results

The [baseline](before.json) used Web module `glassloom-8c471841db215c12`. The [revision](after.json) used `glassloom-6aea22b6140638f7`. The [replay](../../../site/scripts/test-refresh-handoff.mjs) ran on December 29, 2026 on an Apple M2 Max with macOS 27.3.1 (26C91). It used Playwright mouse input in Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 plus Chromium emulated touch through the browser input queue. The viewport was 390 × 844 at 2×.

| Matched mouse checks | Baseline | Revision |
| --- | ---: | ---: |
| Stale refresh after interruption in the final progress callback | 9/24 | 0/24 |
| Stale refresh after interruption while clearing progress | 24/24 | 0/24 |
| Page errors when `enabled()` cancels or destroys the gesture | 5/6 | 0/6 |
| Single refresh after unchanged attribute or unrelated content updates | 12/12 | 12/12 |
| Fresh pulls completing once | 66/66 | 66/66 |

The eight interruptions at each progress stage cover explicit cancellation, destruction, disabling through `enabled()`, a nested scroll, a remove-and-reinsert, disabling and restoring the panel, a simulated document freeze and adding `data-no-pull`. The six availability checks brought the total to 54 interrupted mouse pulls. Stale refreshes fell from 33 to zero.

Chromium reported one touch point. The baseline reached full progress but missed the ordinary touch refresh, so it could not exercise the release callbacks. The revised touch route completed an ordinary refresh once. All 18 interrupted callbacks suppressed refresh without page errors. All four control edits and 22 fresh retries refreshed exactly once. The upward swipe scrolled the pane without claiming touch or refreshing.

The revised routes also check a disabled panel, scrolling away and back during a hold, a 40 px pull below the 64 px threshold and a sideways exit. Physical touchscreens, trackpad momentum and native SwiftUI motion remain unverified.

## WKWebView touch

Xcode 27.3 ran [five XCTest drags](../../../reference/search-web/RefreshPullTests.swift) on each of the [iPhone 17](iPhone-17.json) and [iPad A16](iPad-A16.json) simulators with iOS and iPadOS 27.3. The [scrollable fixture](../../../reference/search-web/RefreshPull.html) used `glassloom-6aea22b6140638f7`. Both devices reported trusted touch input. A 108 px pull refreshed once. Cancelling during the reset suppressed the second refresh, and the next pull refreshed once. The 36 px pull reached 56.25% and cleared without refreshing. A 112 px upward swipe scrolled the pane 102 px on iPhone and 97 px on iPad. The controller claimed none of the 26 upward moves on either device.

## Repeat

Install the [browser dependencies](../../../docs/agent-inspection.md#first-replay), then run from the project root.

```sh
node site/scripts/test-refresh-handoff.mjs
```

Append a versioned module directory to check an extracted Web package. Add `--baseline` after the directory to record an older build. A route that misses the ordinary refresh skips the callback cases in baseline mode only.

Run `scripts/check-webkit-refresh --check-recorded` to grade both saved traces without Xcode. With XcodeGen and the 27.3 simulator runtime installed, run `scripts/check-webkit-refresh /path/to/glassloom-web target/refresh-run` using an extracted package and a new output directory. The runner creates and removes one simulator at a time.
