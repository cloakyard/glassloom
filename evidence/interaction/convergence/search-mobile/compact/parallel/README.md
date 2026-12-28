# Search startup with all three WebGL files in flight

The renderer used to finish downloading before WebKit requested its generated GLSL. The [surface](../../../../../../ports/web/surface.mjs) now starts both imports alongside the WGSL fetch once the context is available. Each file is requested once. On this loopback test, delaying all three responses by 800 ms each made the extra wait easy to measure. The [earlier comparison](../delivery/README.md) delayed only the renderer and WGSL.

## First navigation

| Model and trace | All three requests overlap | Context to first compile | Last link to first status | First frame check | Interactive to live glass |
| --- | ---: | ---: | ---: | ---: | ---: |
| iPhone 17 [before](before/iPhone-17/startup.json) | 0 ms | 1,631 ms | 1,601 ms | 93 ms | 3,605 ms |
| iPhone 17 [after](after/iPhone-17/startup.json) | 825 ms | 843 ms | 1,343 ms | 101 ms | 2,558 ms |
| iPad A16 [before](before/iPad-A16/startup.json) | 0 ms | 1,624 ms | 2,096 ms | 87 ms | 4,051 ms |
| iPad A16 [after](after/iPad-A16/startup.json) | 814 ms | 826 ms | 1,997 ms | 107 ms | 3,321 ms |

The time saved before compilation was close to one injected delay on both models. The time from linking to checking program status still accounts for over a second. The synchronous check after drawing took longer in the new samples. These timings include scheduling on a busy Mac. Neither interval isolates GPU work or the moment pixels appeared on a display.

## Returning to Search

The profiling server marked only the three measured files fresh for a day. Each [iPhone](after/iPhone-17/assets.json) and [iPad](after/iPad-A16/assets.json) capture recorded a single 200 response per asset across both navigations. The [previous phone](before/iPhone-17/assets.json) and [previous tablet](before/iPad-A16/assets.json) did too. The checker rejects a second request, including revalidation.

| Model | Context to first compile | Interactive to live glass | Frame check |
| --- | ---: | ---: | ---: |
| iPhone 17 | 5 → 4 ms | 158 → 180 ms | 3 → 3 ms |
| iPad A16 | 9 → 6 ms | 230 → 116 ms | 3 → 3 ms |

All four repeated visits submitted Lake Cove with the software keyboard. The mixed results give no consistent speedup for a cached visit.

## Visual and agent review

The [comparison](comparison.json) covers 25 phone and 24 tablet accessibility rectangles. All 49 matched. Eight of the eleven first-visit crops matched pixel for pixel. In the [phone strip](after/iPhone-17/controls.webp) only the insertion caret changed during editing and after typing. The [tablet strip](after/iPad-A16/controls.webp) only differed after typing. Each changed area measured 2 × 21 pt, including all blinking pixels.

From the repository root, use Python with Pillow to build a local viewer. It opens without a server. The JSON reports each interval as the later build minus the earlier build in milliseconds. A null pixel bound means an exact match in that crop. A missing or moved control appears in `changedControls`.

```sh
mkdir -p target
python3 scripts/view-webkit-startup.py target/Startup.html --matched --report target/startup.json
cmp target/startup.json evidence/interaction/convergence/search-mobile/compact/parallel/comparison.json
python3 -m unittest scripts.test_webkit_search
node site/scripts/test-webkit-startup.mjs target/Startup.html --matched
```

## Packaged build

Two Web previews produced identical archives with SHA-256 starting `7ee412ef7c19`. All 83 checksums passed. The 82 runtime and example files matched the tested build. On the M2 Max, the extracted preview passed 1,000 restoration checks each in [Chromium](validation/chromium-validation.json) and [WebKit](validation/webkit-validation.json) across WebGPU and WebGL 2. This checks rendering order, resolution and recovery separately from the simulator timings.

## Capture a new pair

Xcode 27.3 on macOS 27.3.1 ran XCTest touch and keyboard input in portrait on fresh iOS 27.3 and iPadOS 27.3 simulators. Each model ran one pair of navigations per build, first `glassloom-c5769f7b7e24dc94`, then `glassloom-caeaa74d49389bb9`. Builds and browser tests shared the host. The captures establish request ordering and control geometry. Measuring physical latency and parity with SwiftUI needs device trials.

Extract both Web previews under `target/before` and `target/after`. The [capture script](../../../../../../scripts/check-webkit-search) needs a new output folder for each run.

```sh
for side in before after; do
  for model in iPhone-17 iPad-A16; do
    scripts/check-webkit-search "target/$side/glassloom-web" "$model" "target/profiles/$side/$model" \
      --profile-startup --delay-assets-ms 800 --delay-glsl-ms 800 --cache-assets
  done
done
python3 scripts/view-webkit-startup.py target/Replay.html --matched --report target/replay.json \
  --before target/profiles/before --after target/profiles/after
```
