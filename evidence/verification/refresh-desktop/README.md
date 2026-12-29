# Elastic refresh on desktop and Web

The [desktop control](../../../crates/glassloom/src/refresh.rs) keeps its original release behavior by default. Choose `GlassRefreshable::elastic` to refresh when a downward pull first crosses the threshold. The content closure receives the progress fraction and the resisted offset in logical pixels. Keep the outer viewport stationary and translate its rows by that offset.

Use `.pickup(px(10.))` to set the initial travel before rows move. Use `.threshold(px(100.))` to override the total distance that triggers a request. Keep the gesture enabled while tracking an active pull and guard concurrent work in the refresh action. Disabling it resets the pull immediately. Provide a labeled, keyboard-accessible Refresh button that invokes the same action.

## Shared response

The [Rust motion module](../../../crates/glassloom/src/refresh/motion.rs) supplies nine defaults to the [Web controller](../../../ports/web/refresh.mjs). Compact layouts and mouse drags use 10 pt of pickup. Larger touch layouts use the first two delivered positions in the recognition band, falling back to a nominal 15 pt if those samples are unavailable. By default the request fires after another 86.5 pt. The first 60 pt after pickup move directly with the contact. Further displacement meets resistance based on the pane height.

A retreat cannot produce a second request. On lift the progress fraction returns to zero and a damped spring brings the rows back to rest. Catching the return carries the visible offset into the new gesture without giving credit toward a request. Reduced motion skips the return animation. The old release mode still allows retreat to disarm a pending request.

## Replay on December 29, 2026

On an Apple M2 Max with macOS 27.3.1 (26C91), the [comparison](../../../scripts/check-refresh-desktop.mjs) replayed the [recorded iOS and iPadOS 27.3 simulator pans](../refresh-handoff/return/README.md) through the production Rust response and mounted browser controls. Each 320 × 360 pt pane received 17 downward pulls from each device, repeated with reduced motion. The replay added an explicit 10 pt pickup to the recorded recognized travel. It used synthetic Touch Events, a controlled animation clock and the original return timestamps. Chromium 161, Firefox 162 and WebKit 27.2 ran at 2×.

| [Result](results.json) | Measurement |
| --- | --- |
| Calls, progress and scheduled returns | Each engine matched Rust over 4,374 observations. Call counts and queued frame counts agreed exactly. Fraction differences stayed below 0.000001. |
| Visible travel | Maximum absolute Rust to Web difference was 0.000011 pt across the three engines. |
| Refresh decisions | All 68 pulls matched the reference decision, including reduced motion replays. Every pull reached zero offset with no active return at 1,250 ms. |
| SwiftUI return positions | At 1,261 standard-motion timestamps, mean absolute error was 1.098 pt. The largest error was 24.452 pt. SwiftUI changes the content inset while loading. The shared response leaves that inset to the host. |

The five Rust control tests include retreat, sideways and upward cancellation, interruption, a late lift, a fresh retry, pickup overrides and a re-grip. The separate Web [gesture handoff](../refresh-handoff/README.md), [travel](../refresh-handoff/response/README.md) and [return](../refresh-handoff/return/README.md) reports reproduced byte for byte.

This compares the desktop response without a GPUI window. Actual desktop gesture dispatch, drawing, trackpad inertia, focus, screen reader announcements and physical device input remain unverified by this test. Reduced motion repeats the standard input positions and does not claim a separate SwiftUI reference recording.

## Reproduce

Use a prepared native checkout and the site dependencies with Playwright browsers. The replay can also take the path to an extracted Web module directory as its first argument.

```sh
python3 scripts/check-control-defaults.py
cargo test --locked -p glassloom --lib refresh::tests
node scripts/check-refresh-desktop.mjs
node site/scripts/test-refresh-handoff.mjs
node site/scripts/test-refresh-response.mjs
node site/scripts/test-refresh-return.mjs
```
