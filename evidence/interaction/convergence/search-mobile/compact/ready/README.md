# The first live WebGPU frame

An eager surface with a ready WebGPU pipeline can submit its first glass frame immediately. If input or geometry already requested a frame, that request owns the draw. A replacement or revoked backdrop invalidates earlier work. The default surface still waits for an animation frame. Use [the eager option](../../../../../../ports/web/README.md#reduce-shader-startup-work) with small, ready backdrops.

## From an interactive bar to live glass

Both versions of Coastline ran in headless Chromium 161.0.8219.4 on an Apple M2 Max with macOS 27.3.1. The VM guests and simulators were stopped during this measurement. The test served the two packages from memory, warmed each once per configuration and alternated their order. It ran a second time with the arguments reversed. Each row covers 16 pairs, or 32 page visits. Times are medians in milliseconds from when the tab bar accepted input.

| Renderer and width | Previous live | New live | Earlier in pairs | Previous next callback | New next callback |
| --- | ---: | ---: | ---: | ---: | ---: |
| WebGPU, 402 px | 43.35 | 33.10 | 14/16 | 56.35 | 33.40 |
| WebGPU, 820 px | 46.80 | 33.35 | 15/16 | 59.60 | 41.60 |
| WebGL 2, 402 px | 66.80 | 67.10 | 4/16 | 77.75 | 78.10 |
| WebGL 2, 820 px | 67.50 | 67.50 | 6/16 | 78.40 | 78.40 |

[Paired timings](timing.json) come from [forward](forward.jsonl) and [reversed](reverse.jsonl) runs. “Live” is the DOM update that reveals the canvas. The next callback ran earlier for all 32 WebGPU pairs. Neither timestamp measures physical display latency or sustained frame rate. The WebGL path kept its previous scheduling.

A [separate instrumented run](phases.jsonl) adds 14 pairs per WebGPU width. At 402 px the median time to finish configuring the canvas was 28.6 ms before and 29.2 ms after. The corresponding medians for the first live state were 47.4 and 32.8 ms. The improvement came after setup. An [independent repeat](repeat.jsonl) reached live glass sooner in all 28 pairs, with smaller median gains of 3.50 ms at 402 px and 4.05 ms at 820 px. The benefit depends on where setup finishes within the frame interval. An earlier experiment overlapped shader loading with device acquisition and reached live glass later at both widths. We dropped it.

The [startup test](../../../../../../site/scripts/test-dock-startup.mjs) holds the frame clock while a real WebGPU pipeline initializes. Only an uninterrupted eager mount may submit before the first tick. It exercises default scheduling, invalidation, resize notification, replacement, suspension, revocation, disposal and two interruptions just before submission.

## Appearance and input

All [16 RGB crops](crops.json) matched the previous package byte for byte at 2×. The comparison covered solid and live states, both widths, light and dark appearances and both renderers. The [cadence test](cadence.json) exercised buttons, navigation, switches, sliders and pickers at simulated 60 and 120 Hz. All 16 configurations passed the checks for stale draws and idle work.

In wide Search a keyboard or secondary click can leave the field without a reported focus destination. The bar now remembers the exit gesture through the browser’s default action. In the [isolated focus comparison](focus.json) Tab, Shift+Tab and a secondary click on Lake Cove restored the destinations in nine of nine cases, up from four. A secondary click inside the field kept editing in all three browsers. The final [browser replay](../../../../../../site/scripts/test-coast-startup.mjs) also covers cancelled exits and composition. Input came from Playwright on macOS using Chromium, Firefox and WebKit.

## WebKit on the simulators

The [comparison](comparison.json) covers fresh iPhone 17 and iPad A16 simulators on 27.3, one at a time. WebKit used WebGL 2. These checks ran alongside other tests. A hardware WebGPU improvement on macOS cannot explain changes in these samples.

| Device and package | Interactive to live (ms) | Longest callback gap (ms) | Callbacks during linking | Opening and return |
| --- | ---: | ---: | ---: | --- |
| [iPhone before](before/iPhone-17/startup.json) | 2,368 | 142 | 130 | [Solid then live](before/iPhone-17/rest.json) |
| [iPhone after](after/iPhone-17/startup.json) | 2,121 | 496 | 90 | [Both live](after/iPhone-17/rest.json) |
| [iPad before](before/iPad-A16/startup.json) | 2,101 | 486 | 97 | [Both live](before/iPad-A16/rest.json) |
| [iPad after](after/iPad-A16/startup.json) | 2,258 | 544 | 100 | [Both live](after/iPad-A16/rest.json) |

All 49 portrait rectangles matched. The first iPhone opening changed across most of the dock. Two other phone crops differed only around the caret, and the six iPad crops matched exactly. During these four initial visits the clock reported 0 ms inside the first WebGL flush and 0 ms between its return and the next poll. The trace has millisecond resolution. The [previous iPad gap](../launch/README.md) did not repeat. Cold startup and physical presentation remain open.

## Rotating with the keyboard open

On the [first phone rotation](after/iPhone-17/rotation-first.json), the measured field height was 44 pt on the left and 45.045 pt on the right. The difference exceeded the 1 pt limit. The destination opened and the keyboard dismissed. The [first iPad run](after/iPad-A16/rotation-first.json) passed. A single reading cannot distinguish a transient keyboard adjustment from a persistent shift.

The [XCTest replay](../../../../../../reference/search-web/SearchRotationTests.swift) now saves every reading and requires two consecutive sets of identical bounds at least 100 ms apart. After five attempts it fails. It never chooses a measurement by proximity to the reference. The original tolerance, keyboard checks, hit targets and destination checks still apply.

In a new [iPhone run](after/iPhone-17/rotation.json) and [iPad run](after/iPad-A16/rotation.json), the first two readings agreed in all six states per device. All 38 phone and 28 tablet rectangles matched the earlier reference. This verifies the sampled resting positions. Continuous motion during rotation remains unverified.

## Repeat the checks

Use two extracted Web packages, with `BEFORE` pointing to the previous `glassloom-web` directory and `AFTER` to the new one. Install the site dependencies and Playwright Chromium. Use a hardware GPU for the timing and crop commands.

```sh
mkdir -p target
node site/scripts/measure-coast-latency.mjs "$BEFORE" "$AFTER" > target/forward.jsonl
node site/scripts/measure-coast-latency.mjs "$AFTER" "$BEFORE" > target/reverse.jsonl
python3 scripts/compare-coast-latency.py target/forward.jsonl target/reverse.jsonl
node site/scripts/measure-coast-latency.mjs "$BEFORE" "$AFTER" --webgpu-stages > target/stages.jsonl
node site/scripts/measure-dock-startup.mjs "$BEFORE" target/gpu-before --webgpu
node site/scripts/measure-dock-startup.mjs "$AFTER" target/gpu-after --webgpu
```

For WebGL 2, omit `--webgpu` and choose unused output directories. To replay the simulator observations without a device, use Python with Pillow from the repository root.

```sh
captures=evidence/interaction/convergence/search-mobile/compact/ready
python3 scripts/view-webkit-startup.py target/Glassloom-Startup.html \
  --before "$captures/before" --after "$captures/after" --report target/ready.json
node site/scripts/test-webkit-startup.mjs target/Glassloom-Startup.html --ready
```
