# Reopening Search as the keyboard leaves

When focus returned to compact Search before the keyboard reappeared, the editor jumped to the bottom of the screen. In the [browser replay](pressure.json), the largest jump was 297.85 CSS px. The revised field held its center across all 30 focus changes. On the next sample 16 ms later its center was within 0.008 px of an uninterrupted dismissal.

## What changed

The [Web controller](../../../ports/web/tab-search.mjs) and [Rust geometry](../../../crates/glassloom/src/navigation/search.rs) preserve the original downward travel when horizontal motion reverses. A fresh keyboard rectangle takes over positioning. A hardware keyboard can leave the field at the bottom. In that case, no pending animation should survive the return. The ordinary opening and closing springs keep their existing timing.

| Time after Close | Largest jump before | Largest jump after |
| ---: | ---: | ---: |
| 16 ms | 297.850 px | 0 px |
| 48 ms | 242.484 px | 0 px |
| 93 ms | 151.183 px | 0 px |
| 127 ms | 96.367 px | 0 px |
| 185 ms | 38.600 px | 0 px |

For each row, the [test](../../../site/scripts/test-search-pressure.mjs) reopens Coastline with the query “77”, checks focus and the vertical center, then supplies a different keyboard height. All six combinations of browser and reading direction preserved the query and moved the editor to the new keyboard. Repeating the interruption with no keyboard left zero pending callbacks. A separate dock flush with the bottom of the viewport used to jump 160.5 px at 93 ms. It kept its center and settled with the required extra pixel of clearance in all six cases.

## Scope

On December 28, 2026 we used Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 on macOS 27.3.1 (26C91), Apple M2 Max. Each used a 402 × 874 CSS px viewport, both reading directions, opaque controls, a manual frame clock, synthetic button events, native input focus and simulated overlay keyboard geometry. The Rust unit test uses an offset pane, extra reversals, skipped frames, reduced motion and a second keyboard.

The [iPhone 17 SwiftUI Close measurements](../../interaction/convergence/search-apple/close/README.md) cover uninterrupted travel on iOS 27.3. Against those 34 samples, mean vertical error stayed at 8.2 px in every Web run. The new interruptions compare against each browser’s own uninterrupted path. They do not establish SwiftUI timing during a reversal, physical touch latency or GPU presentation time.

## Reproduce

Use the site dependencies and Playwright browsers. The [saved report](pressure.json) retains the focus changes, repeat, flush position and Close errors from the comparison. Each `flush` array contains the vertical center before and after focus, its settled center, and the number of remaining callbacks.

```sh
cargo test --locked -p glassloom --lib navigation::search::
node site/scripts/test-search-pressure.mjs
# Use extracted Web packages to compare releases.
GLASSLOOM_WEB_PACKAGE=/path/to/current/glassloom-web \
  node site/scripts/test-search-pressure.mjs --compare /path/to/earlier/glassloom-web target/pressure.json
```

## Simulator startup

The [iPhone 17](phone/frames.json) and [iPad A16](tablet/frames.json) used XCTest taps and keyboard input in WKWebView on iOS and iPadOS 27.3, Light, portrait, standard motion and transparency. They submitted Lake Cove and passed the [settled layout comparison](../../../scripts/check-webkit-search) against SwiftUI. The 25 phone and 24 tablet rectangles across 11 states also matched the preceding build `glassloom-f30db2427ba73d27` exactly. The simulator sequence opens Search and dismisses it normally. The rapid interruption tests above use a controlled desktop browser clock.

**The first phone screenshot showed an opaque Search button.** Compare the [phone controls](phone/controls.webp) with the [tablet controls](tablet/controls.webp). Read each strip from the top down, starting on Guide, then selecting Search, focusing, typing and returning. The tablet includes an extra outside tap. The [phone launch](phone/rest.json) had a median RGB of 247, 248, 250 at startup and 127, 193, 225 on return. The [run without the timing probe](phone/without-probe.json) also caught the fallback. The [tablet Search pixels](tablet/rest.json) were identical at both stops.

On the [instrumented phone](phone/startup.json) the first navigation took 2,158 ms from usable controls to live glass. The interval from the last link call to the first link status check was 1,769 ms. The browser delivered 101 animation callbacks during that interval. The first frame check took 85 ms. On a second navigation the three times were 214, 50 and 5 ms. Other tests ran concurrently. These page-clock intervals include scheduling and driver waits. They cannot isolate GPU compilation or measure a physical display.

After the other suites finished, a [fresh simulator](phone/repeat/startup.json) running the extracted ZIP took 1,663 ms on first navigation and 157 ms on second navigation. The first link interval was 1,347 ms. This time the [initial screenshot](phone/repeat/controls.webp) showed glass. Its [Search button](phone/repeat/rest.json) matched the returned button pixel for pixel. This was a repeat of the same package. Neither the first screenshot time nor the system load was held constant. Retain both results when evaluating startup.

The opt-in `--require-matched-rest` check compares the original Search button with the same region after dismissal. It rejects a mean absolute difference above one level per RGB channel or a median within two levels of a known opaque Coastline face, even if both screenshots match. The [agent guide](../../../docs/agent-inspection.md#diagnose-a-delayed-search-lens) explains how to keep the first sample and investigate differences. Do not use this threshold on unrelated artwork or intentionally opaque controls.

## Web preview

Two builds of `glassloom-eb2a93b570e4334a` produced the same ZIP with SHA-256 `4823dc4eacacf302a4e7cf8d278d63b201219a1a2ec3f214fadc909e6204a52a`. All 84 manifest entries passed. The runtime and example files used on the simulators matched the extracted files. On the Apple M2 Max, [Chromium](package/chromium-validation.json) and [WebKit](package/webkit-validation.json) each passed 1,000 WebGPU and WebGL 2 restores. Run `node site/scripts/check-apple-gpu.mjs evidence/verification/search-refocus/package --validation-only` to recheck the reports. The desktop recovery checks do not measure mobile GPU timing.
