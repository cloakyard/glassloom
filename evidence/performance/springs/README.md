# Scalar spring samples on Apple runtimes

The [driver](../../../scripts/spring_bench.rs) measures elapsed wall time to
produce a position **and** an instantaneous velocity for one scalar spring.
The primary comparison gives each solver one public call per sample.

- [Glassloom](../../../crates/glassloom/src/spring.rs) calls `GlassSpring.sample`.
- [SwiftUI](../../../reference/interaction/SpringBench.swift) calls
  `Spring.update(value:velocity:target:deltaTime:)` with the initial state
  restored for each input.
- A second SwiftUI control uses separate `value` and `velocity` queries,
  as in the [numerical reference](../../../reference/interaction/SpringSamples.swift).

The [slider release benchmark](slider/README.md) isolates the 350 ms and
450 ms smooth responses used by the touch slider. It uses the same timing
protocol with a separate set of inputs and devices.

## Results

On December 27, 2026, Glassloom took less wall time than SwiftUI's
single-call update in all 12 paired rounds on each runtime. The three
timing columns show median nanoseconds per position and velocity pair.
The final column gives the median and range of SwiftUI update time divided
by Glassloom time **within each round**.

| Runtime | Glassloom | SwiftUI update | SwiftUI separate queries | Paired ratio (range) |
| --- | ---: | ---: | ---: | ---: |
| [macOS 27.3.1](macOS/results.json) | 10.94 | 143.59 | 198.97 | 13.16× (9.72–13.66) |
| [iPhone 18 Pro simulator, iOS 27.3](iPhone/results.json) | 11.52 | 75.72 | 105.36 | 6.53× (6.04–8.09) |
| [iPad Pro 13-inch M5 simulator, iPadOS 27.3](iPad/results.json) | 11.61 | 92.55 | 125.06 | 7.25× (3.90–9.16) |

All three runs produced identical sample files after decompression. Both
SwiftUI methods matched the reference exactly. Glassloom's largest absolute
errors were 3.37 × 10⁻⁷ pt in position and 1.01 × 10⁻⁵ pt/s in velocity.

The host was an Apple M2 Max running macOS 27.3.1 (26C91), Xcode 27.3
(27C47), Swift 6.4.4 and Rust 1.101.0. The simulators used build 24C64.
The benchmark came from `f70f2eb11` and the spring source from `7489e0264`.
These runs followed a large Xcode test suite. The host's one-minute load
averages before the three runs were still high at 330.45, 287.27 and
238.20. Individual timings varied substantially, especially in the iPad
simulator. The paired ranges describe this session on one shared Mac.

## Method

Each target runs its own optimized build of the existing reference to
generate all 2,480 inputs and expected outputs. Five responses, four initial
states and 124 times cover the first second at 120 Hz, two interruptions
at 93 and 147 ms, and a two-second sample. Each solver receives the same
input rows. Rust converts durations to nanosecond precision before timing.

The [runner](../../../scripts/spring_bench.py) builds the production Rust
module as a separate optimized library with `rustc -O` and the SwiftUI
adapter with `swiftc -O -whole-module-optimization`. A single native process
per target uses the same monotonic wall clock and output buffer. The Swift
adapter crosses the C boundary once per 2,480 samples. Both languages read
preconstructed springs and write both outputs for every input. Rust marks
each traversal's input and entire output opaque to the optimizer.

After eight warm-up traversals per method, each of 12 rounds tests all
three methods in sequence. All six permutations occur twice. Each timed
block covers 128 complete traversals, or 317,440 input rows. After every
block the driver checks all final outputs for exact agreement with that
method's warm-up output. The independent check against the reference uses
the same strict absolute limits as [check-springs](../../../scripts/check-springs.rs),
below 0.000001 pt and 0.00002 pt/s. Compilation, process launch, parsing,
input and output allocation, spring creation, validation and printing are
outside the timed blocks.

Each target retains raw wall times and build details in `capture.json`.
The compressed text rows contain the eight original reference columns
followed by three position and velocity pairs in Glassloom, SwiftUI update
and SwiftUI query order. The report gives median, minimum and maximum
block time per sample. Ratios are paired within rounds before taking the
median, separately for each execution order and overall.

## Scope

A synthetic CPU workload uses no window, pointer, touch, display clock or
rendering commands. It does not measure GPU cost, energy, animation
fidelity, event-to-display latency or whole-framework performance.
Simulator processes run on the Mac's CPU. They cannot establish throughput
on a physical iPhone or iPad. Each target has one process and 12 repeated
blocks per method. The repetitions share a host and execution conditions.
CPU scheduling, clock frequency and caches can influence individual times.

## Reproduction

From a clean checkout on an Apple silicon Mac, use the active Xcode and
stable Rust toolchain. The commands create fresh output directories.
For the simulator runs, set `PHONE` and `PAD` to booted iOS and iPadOS 27
simulator UDIDs. The script neither boots nor shuts down devices.

```sh
python3 scripts/spring_bench.py target/spring-mac --capture
rustup target add aarch64-apple-ios-sim
python3 scripts/spring_bench.py target/spring-phone --capture --simulator "$PHONE"
python3 scripts/spring_bench.py target/spring-pad --capture --simulator "$PAD"
```

Use `--smoke` without a directory to check only the numerical results.
Regrade the saved samples, release timings and launch orders with Python
3.10 or later on any platform.

```sh
for target in macOS iPhone iPad; do
    python3 scripts/spring_bench.py evidence/performance/springs/"$target" --check-recorded
done
```
