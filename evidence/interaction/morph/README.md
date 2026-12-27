# One spring for the glass outline

[GlassMorph](../../../crates/glassloom/src/morph.rs) and [createGlassMorph](../../../ports/web/spring.mjs) share the 350 ms smooth response. Width, height and radius use one exponential per moving sample. Position remains under the pointer's control. Retargeting first samples the current position and velocity on all three axes. The first shape, a reduced-motion change and a completed transition land exactly. A settled outline requests no animation frame.

## Motion and grip

On macOS 27.3.1 (26C91), [the spring replay](../../../scripts/check-springs) matched Rust and Web at 931 timestamps. The maximum length difference was 0.00000000000004 pt. The replay includes a sparse sequence and 30, 60, 90, 120 and 144 Hz sequences with a reversal, a late event, a frozen grip, release and reduced motion. The scalar spring was checked separately against 2,480 SwiftUI positions and velocities. This measures numeric agreement, leaving SwiftUI silhouette and optical comparisons during motion open.

In [the native replay](../../../reference/inspection/studio.rs), a simulated press selects Circle and grabs the visible capsule before another paint. The contact is 114 pt from center, 44 pt beyond the destination circle. On M2 Max Metal at 2× the 245 × 105 pt capsule stayed centered at (490, 320), lifted to 261 × 121, moved to (420, 438) with the same grip, then returned and settled at exactly 140 × 140. The test compares paint commands and photographic patches in the hidden window. The [Web check](../../../examples/morph/README.md) also grabs a shrinking edge while the shape is in flight.

```sh
scripts/check-springs
python3 scripts/inspect-macos.py run native/studio --scenario morph-grip --capture frames
```

## CPU cost

[Run the benchmark](../../../scripts/bench-morph) on macOS using `python3 scripts/bench-morph`. It compiles the production sampler and a copy in a temporary directory with Rust optimizations. Only the copy's active calculation changes. It calls the scalar smooth spring three times. [The runner](compare.rs) checks 240,000 results per path, warms both implementations, alternates run order and measures 239,988 timed samples per run. Inputs target a new shape every 12 frames on a simulated 120 Hz clock. Both inputs and outputs pass through `black_box`.

Median thread CPU time in nanoseconds per moving outline on M2 Max, Rust 1.101.0

| Run | Three scalar evaluations | Shared evaluation | Pairs favoring shared |
| --- | ---: | ---: | ---: |
| [Concurrent builds](loaded.txt) | 53.703 | 37.542 | 14 of 14 |
| [Repeat after the Mac build](repeat.txt) | 34.197 | 18.277 | 14 of 14 |

The maximum coordinate difference was below 6 × 10⁻¹⁴ pt, with identical active flags. Scheduling and clock frequency changed between runs. Settled costs were sensitive to ordering. These measurements cover arithmetic and sampler state only. They exclude view layout, rendering and display latency and cannot establish an advantage over SwiftUI.
