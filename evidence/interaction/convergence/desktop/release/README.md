# A continuous tab release

On a 36 pt tab, holding a second tab for 228 ms instead of 227 ms could add 12.77 pt to its width during recovery. The [Rust lens](../../../../../crates/glassloom/src/navigation/lens.rs) now blends the return period and the remaining lateral bend using the same press clock as the [Web dock and picker](../../../../verification/dock-feedback/release/README.md). With the default 350 ms period the blend starts at 170.625 ms and ends at 284.375 ms. Selection still commits on lift. Custom lenses and pointer motion keep their own response.

## Comparing releases

The [integration test](../../../../../crates/glassloom/tests/tab_release.rs) changes the duration of a contact one millisecond at a time from 160 to 300 ms. It compares the resulting bounds at equal times after release, for three slot heights, five paths and three paint schedules (60 Hz, 120 Hz and no intervening paint). Paths cover one or two slots, a drag then pause, a cancellation and pressing the selected tab. The 6,300 comparisons ran on an Apple M2 Max with macOS 27.3.1 (26C91). These are logical bounds in the Rust model.

| Difference between 227 and 228 ms on a 36 pt two-slot switch | [Before](before.txt) | [After](after.txt) |
| --- | ---: | ---: |
| Center, pt | 3.7517 | 0.0495 |
| Width, pt | 12.7673 | 0.1723 |
| Height, pt | 11.6067 | 0.1566 |

The maximum across all durations, axes and paths fell from 12.7673 to 0.5135 pt. The remaining peak occurs in the center of a 54 pt control. The test also checks direct touch against an opt-in touch response with mouse input, and compares automatic mouse behavior with the forced pointer profile, with and without reduced motion.

## SwiftUI comparison

[Replay results](reference.json) compare `728c1cd46` and `5004d333d` on 216 saved contacts. All 1,944 sampled bounds in the five studies have matching hashes. Separately, replaying 767 measured [iOS and iPadOS 27.3 tab poses](../../../apple-27/tabs/README.md) gave unchanged mean absolute center errors of 8.017 pt at press, 5.443 pt on drag and 1.865 pt on release. Physical touch, display timing and a matching SwiftUI sweep at the threshold remain open. The one-millisecond experiment measures continuity.

```sh
cargo test --locked -p glassloom --features gpui/glass-presentation-trace --test tab_release -- --nocapture
python3 scripts/check-tab-releases --turns 728c1cd46 5004d333d
```
