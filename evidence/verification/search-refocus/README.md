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
