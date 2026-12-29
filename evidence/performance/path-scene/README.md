# Less CPU work for paths and solid glass rims

On December 30, 2026, an Apple M2 Max running macOS 27.3.1 (26C91) and Rust 1.101.0 completed all 64 paired CPU measurements faster with the revised renderer. The [benchmark](probe.rs) prepares 12 changing contours per scene or replays the previous scene. These are release-mode CPU measurements. They exclude input, GPUI layout, GPU execution and display latency.

| Work per scene | Previous median | Revised median | Time saved | Allocation requests before → after |
| --- | ---: | ---: | ---: | ---: |
| 12 continuous fills with one square corner each | 14.51 µs | 10.41 µs | 28.3% | 96 → 12 |
| 12 inside strokes | 96.65 µs | 83.08 µs | 14.0% | 264 → 156 |
| 12 solid faces with top and bottom rims | 267.68 µs | 88.67 µs | 66.9% | 1,823.5 → 536.5 |
| Replay 12 fills in a new scene | 3.53 µs | 1.43 µs | 59.6% | 24 → 12 |

The [raw timings](results.json) include 16 pairs per workload. Execution order alternated after a warm-up. Each timed batch used 720 scenes or 12,000 replays. Other development checks were running concurrently. A [separate executable](count.rs) counted allocations and reallocations over 240 scenes twice. Counts agreed between runs. The averages can be fractional because changing the radii changes the number of triangles. Requested bytes include replacement capacities on growth and do not describe peak memory.

A [clean build of both revisions](repeat.json) repeated all 64 wins and produced the same geometry hash and allocation counts. Median reductions in the repeat were 26.3% for fills, 11.3% for strokes, 66.7% for rims and 59.5% for replay.

## Changes

- The [GPUI renderer used on Mac and Windows](../../../patches/gpui-0.2.2-path-scene.patch) keeps the clip on the path. The unused per-vertex mask is gone, reducing each CPU vertex from 32 to 16 bytes. GPU formats and clip equations stay the same.
- Known vertex counts reserve space once. An owned paint submission consumes its buffer when scaling. The borrowed scaling API remains available to callers that keep their original path.
- The replay list points into the scene’s paths. Sorting repairs those indices so a disjoint path can move earlier without changing which geometry a partial replay retrieves.
- [Solid continuous glass](../../../crates/glassloom/src/shape.rs) tessellates one outline for the face and both clipped edges. That change also applies to Linux, whose renderer uses a separate GPUI version. No outlines are retained between paints.

## Checks

The two builds produced identical traces for 1×, 1.25×, 1.5× and 2× scaling. Each trace includes vertex positions, curve coordinates, colors, clips, bounds and draw order. It checks individual operations after sorting, whole scenes, a second partial replay, clipped and empty paths and layer boundaries. Repeated CPU runs use a small window substitute for the paint callback and the production scene, path builders and scaling code.

A separate Mac replay used the actual GPUI window, Metal and scripted pointer and keyboard input. All 54 light and dark client images from the [Shapes board](../../verification/desktop-shape-masks/README.md) matched the preceding build pixel for pixel, including moving stripes, solid backgrounds and focus changes. The [inherited-corner replay](../../verification/inherited-corners/README.md) also exercised clocked motion and cancellation. All 56 images in the four new runs matched the saved captures byte for byte after RGB decoding. All 112 input states passed, including cancellation, keyboard focus and exact restoration. Windows 11 ARM used scripted pointer, SendKeys and UI Automation at 96 DPI. Ubuntu 26.10 ARM used Xvfb, software Vulkan, xdotool and AT-SPI at 1×. Both guests ran separately in UTM. A separate Debian 13 ARM container also passed, with a maximum difference of one RGB level in the live row compared with Ubuntu. The input sequences do not establish physical touch latency or a display frame budget.

## Repeat on macOS

Run from a checkout containing both revisions, with Xcode, Python 3 and the project’s Rust toolchain available. The [repeat script](repeat) builds isolated copies of `11c558536` and `b2a57071c`, checks that their traces match, runs the two executables per build and cleans its temporary directory. The second command recalculates the saved medians without compiling.

```sh
evidence/performance/path-scene/repeat > /tmp/glassloom-path-results.json
python3 evidence/performance/path-scene/measure.py
```
