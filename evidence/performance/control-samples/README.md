# Sampling active control motion

[Switch travel and deformation](../../../crates/glassloom/src/switch.rs) now share one elapsed time on a paint or turn. A stationary center can still carry strain. A [slider](../../../crates/glassloom/src/slider.rs) without travel can skip the drag clock. It can skip the width calculation only when it also has no inherited strain or strain rate. A [toolbar action](../../../crates/glassloom/src/toolbar_highlight.rs) at rest skips the idle lift and tint clocks independently.

[Paired replay](results.json) of `fa1f02b1b` and `c9ef8b6e3` matched all 48,858 sampled states bit for bit, including the controllers’ animation flags. No motion constants changed.

| Controller | Traces | Inputs | Sample times | Elapsed evaluations before | After |
| --- | ---: | ---: | ---: | ---: | ---: |
| Switch | 6 | 146 | 8,815 | 26,845 | 18,232 |
| Toolbar | 6 | 54 | 2,674 | 7,179 | 5,711 |
| Slider | 60 | 3,730 | 37,369 | 71,036 | 62,851 |

The slider evaluated the width blend 2,130 times instead of 6,385, a 66.6% reduction. This count excludes frames after the lift has finished, which already skipped blending.

## Reproduce

Run with Python 3 and Rust from a checkout containing both revisions. The Cargo tests require a prepared checkout and cached dependencies.

```sh
set -e
study=evidence/performance/control-samples
python3 "$study/measure.py" | diff -u "$study/results.json" -
cargo test --locked --offline -p glassloom --lib --tests
```

The [driver](measure.py) extracts the Rust controllers at both revisions. The [replay](replay.rs) counts calls to `saturating_duration_since` and entries into the slider width blend. The counter measures source-level work. An optimizer may already combine some operations. It cannot establish a change in wall time, GPU cost or display cadence.

Each trace uses the SwiftUI command and capture timestamps. The replay normalizes the clock to the earliest event or frame and rounds to nanoseconds. Input wins ties. Floating-point output digests can vary by platform. The driver checks the following outputs on the same machine.

* **Slider** uses the [stroke](../../interaction/apple-27/slider-strokes/README.md), [catch](../../interaction/apple-27/slider-catch/README.md), [pacing](../../interaction/apple-27/slider-pacing/README.md), [stepped](../../interaction/apple-27/slider-stepped/results.json) and [return](../../interaction/apple-27/slider-return/README.md) clocks. Position inputs follow [the mouse fixture](../../../reference/interaction/SliderReplay.swift). The replay checks lift and strain with both derivatives.
* **Switch** uses [held and reversed drags](../../interaction/switch/braking/) from the [switch fixture](../../../reference/interaction/SwitchReplay.swift). It checks lift, horizontal position, stretch and track press.
* **Toolbar** uses [pointer recordings](../../interaction/library-toolbar-motion/) with the [recorded press, exit and re-entry sequence](../../../reference/interaction/toolbar-motion.json). It checks the frame's lift and tint opacity.

The mouse studies used macOS 27.3.1 (26C91) for sliders and 27.2.1 (26B131) for switches and toolbar actions, both appearances, standard motion. The replay omits rendering, event delivery and layout. It represents GPUI's logical pixels by their underlying f32 and uses no toolbar toggle payload. It cannot measure agreement with native pixels or physical touch. Rust tests additionally exercise reduced motion, coalesced reversals and catches at zero strain with a nonzero derivative.
