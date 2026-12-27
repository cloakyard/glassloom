# Slider release springs on Apple runtimes

Glassloom computed a scalar position and velocity in less time than SwiftUI’s single-call update in **all 12 paired rounds on each runtime**. The two solvers agreed within 0.000001 pt in position and 0.00002 pt/s in velocity on every tested input.

This measures the two smooth spring responses used for [slider release](../../../../crates/glassloom/src/slider_control/momentum.rs). The [touch study](../../../macos/inspection/momentum/README.md) separately measures how closely projected bindings follow a SwiftUI slider. Different event grouping, launch velocities or targets can produce different landings even when two solvers agree.

## Timing

The first three numbers are median nanoseconds per position and velocity pair. The last column gives the median and full range of SwiftUI update time divided by Glassloom time **within each round**.

| Runtime | Glassloom | SwiftUI update | SwiftUI separate queries | Paired ratio (range) |
| --- | ---: | ---: | ---: | ---: |
| [macOS 27.3.1](macOS/results.json) | 5.29 | 125.03 | 179.32 | 23.45× (17.20–24.49) |
| [iPhone 17 simulator, iOS 27.3](iPhone/results.json) | 9.28 | 168.83 | 329.39 | 16.55× (4.78–90.61) |
| [iPad A16 simulator, iPadOS 27.3](iPad/results.json) | 5.81 | 63.35 | 106.96 | 10.66× (6.90–12.63) |

The iPhone simulator showed the most variation. Glassloom’s block averages ranged from 5.75 to 26.74 ns per sample and SwiftUI’s update ranged from 74.03 to 663.33 ns. All rounds are included. The paired median was 20.32× when Glassloom ran first and 16.55× when SwiftUI ran first. The direction of the difference held in both orders. Its magnitude varied too much to use the highest ratio as a typical result.

All three runs took place sequentially on December 27, 2026 on one Apple M2 Max running macOS 27.3.1 (26C91), Xcode 27.3 (27C47), Swift 6.4.4 and Rust 1.101.0. Both simulators used build 24C64. Each target had one benchmark process. Repeated blocks share caches and host scheduling conditions. Simulator timings reflect the Mac CPU and cannot rank physical devices. The benchmark excludes input dispatch, frame scheduling, GPU rendering and display latency. It cannot establish a speed advantage for a complete control or application.

## Inputs and accuracy

The [runner](../../../../scripts/spring_bench.py) defines 20 initial states across both directions. Each uses zero bounce and 124 independently evaluated times, with 109 ticks from 0 through 450 ms at 240 Hz plus 15 intermediate times. Each method produces 2,480 pairs per traversal. Timing combines both responses. The error columns below give maximum absolute differences between Glassloom and the [SwiftUI reference](../../../../reference/interaction/SpringSamples.swift).

| Response | Inputs | Position error (pt) | Velocity error (pt/s) |
| --- | ---: | ---: | ---: |
| 350 ms projected travel | 1,240 | 5.08 × 10⁻⁸ | 1.46 × 10⁻⁶ |
| 450 ms return to lift | 1,240 | 2.81 × 10⁻⁸ | 8.10 × 10⁻⁷ |

- Projected travel uses 180, 204, 240, 270 and approximately 303 pt/s. The target is 99 ms of travel minus 1, 1, 1, 5 and 10 pt respectively. Initial spring velocity is one quarter of the input velocity.
- Return to lift uses initial velocities of 60, 70, 80, 90 and 95 pt/s. Start and target coincide. Both responses are sampled directly, including at 450 ms, without forcing the final binding to its target.

The three decompressed sample files were byte-identical. Both SwiftUI paths matched the reference exactly. Rust converts elapsed time to nanosecond precision. The [driver](../../../../scripts/spring_bench.rs) calls [GlassSpring.sample](../../../../crates/glassloom/src/spring.rs) and the [SwiftUI adapter](../../../../reference/interaction/SpringBench.swift) calls either `Spring.update` or separate value and velocity queries. Each sample starts from its original state. The adapter crosses the C boundary once per traversal.

The [shared timing protocol](../README.md#method) uses optimized builds, eight warm-up traversals per method, then 12 rounds covering all six method orders twice. Each timed block runs 128 traversals, for **3,809,280 timed samples per method per runtime**. Construction, allocation and validation occur outside the clock. Raw timings, toolchain details and source hashes are in the [Mac](macOS/capture.json), [phone](iPhone/capture.json) and [tablet](iPad/capture.json) captures.

## Reproduce

From the repository root, verify all three saved runs on any platform with Python 3.10 or later. This rechecks the workload, samples, execution order and computed reports without compiling or starting a simulator.

```sh
for target in macOS iPhone iPad; do
    python3 scripts/spring_bench.py --slider --check-recorded "evidence/performance/springs/slider/$target"
done
```

To collect new timings, use an Apple silicon Mac with Xcode, the iOS 27.3 runtime, stable Rust and fresh output directories. Run one target at a time. These commands create and remove a temporary simulator for each device.

```sh
rustup target add aarch64-apple-ios-sim
python3 scripts/spring_bench.py --slider --capture target/slider-spring-macOS

capture_slider_springs() (
    set -e
    device=$(xcrun simctl create "Slider springs $1" \
        "com.apple.CoreSimulator.SimDeviceType.$2" com.apple.CoreSimulator.SimRuntime.iOS-27-3)
    remove_spring_simulator() {
        xcrun simctl shutdown "$device" >/dev/null 2>&1 || true
        xcrun simctl delete "$device"
    }
    trap remove_spring_simulator EXIT
    xcrun simctl boot "$device"
    xcrun simctl bootstatus "$device" -b
    python3 scripts/spring_bench.py --slider --capture --simulator "$device" "target/slider-spring-$1"
)
capture_slider_springs iPhone iPhone-17
capture_slider_springs iPad iPad-A16
```
