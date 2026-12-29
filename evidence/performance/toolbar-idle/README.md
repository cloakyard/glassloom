# Idle toolbar feedback

[GlassButton](../../../crates/glassloom/src/button.rs) now lets [toolbar feedback](../../../crates/glassloom/src/toolbar_highlight.rs) request the layout and paint timestamps only when needed. Once lift and tint have both returned to rest, hover still resolves after hit testing. A new pointer edge, a touch preview or a change in appearance or Reduce Motion wakes the controller. Keeping the original transitions allows a delayed touch to sample the earlier lift, velocity and tint.

## Recorded input

Across six light and dark macOS mouse recordings, the [replay](run.rs) matched **all 2,674 frames** between `8d94af312` and `a3fad6aa2`. It compares the exact bits of lift and signed tint plus the request for another frame. Layout and paint clock reads fell from **5,348 to 2,972** (44.4%). The count excludes initialization and input timestamps.

The 54 [pointer commands](../../../reference/interaction/toolbar-motion.json) and sample times come from [SwiftUI toolbar recordings](../../interaction/library-toolbar-motion/) on macOS 27.2.1 (26B131), with standard motion. The old and new Rust controllers receive the same timestamps. This checks controller equivalence. Pixel agreement, real touch input and presentation timing remain unmeasured here.

## CPU time

The table shows median nanoseconds per layout and paint sample on an Apple M2 Max running macOS 27.3.1 (26C91), Rust 1.101.0 with optimization, December 29, 2026. The first run overlapped a Rust build. The second followed the build.

| Feedback | [Concurrent run](concurrent.csv) before → after | [Repeat](repeat.csv) before → after |
| --- | ---: | ---: |
| Rest | 38.30 → 3.91 | 37.67 → 3.88 |
| Hover | 38.36 → 3.91 | 37.84 → 3.85 |
| Settled after release | 74.06 → 3.91 | 73.43 → 3.91 |
| Active press | 80.07 → 81.53 | 79.42 → 81.15 |

Idle cases improved in all 24 pairs. Active press retained both clocks and took about 1.5–1.7 ns longer. Each run alternates order across two warmup and twelve measured pairs of 65,536 samples. CSV times are totals in nanoseconds. A pressed action must stay in motion throughout the timed batch. The benchmark excludes setup, GPUI state access, preference lookup and drawing.

## Reproduce

The [driver](measure.py) extracts both controllers from Git, checks the shared spring and tracking code, and reuses the [recorded input reader](../control-samples/measure.py). Six standalone tests use a drop callback for subscriptions and omit the GPUI geometry test. The Cargo command runs the full toolbar module in a prepared checkout.

```sh
python3 evidence/performance/toolbar-idle/measure.py /tmp/glassloom-toolbar.csv
cargo test --locked -p glassloom --lib toolbar_highlight
```
