# Search controls on the iPhone and iPad simulators

**The recorded layout stayed fixed across builds. Startup times varied.** Interactive to live glass fell by 365 ms on the first iPhone visit. It rose by 146 ms on the first iPad pair and 292 ms on the repeat. The second visit was slower on the phone and faster on the tablet. These samples do not establish a general speedup.

The [first comparison](comparison.json) covers `glassloom-caeaa74d49389bb9` before and `glassloom-fc34b87dafd1c98e` after the control and shader changes. Both models ran the earlier package first. The [repeat](repeat/comparison.json) ran the newer package first on the iPad. **Only the iPad was repeated.** The matched viewer requires both models, so the repeat report reuses the original phone files as a fixed reference.

## Isolated startup cost

The [alternating pairs](bench.json) measured a pressed button with a new device or context for each mount in Chromium 161.0.8219.4 on macOS 27.3.1. With sources already loaded, the median time through first canvas readback fell from 1,189.5 to 990.5 ms on WebGPU and from 1,061.5 to 847 ms on WebGL 2. Each backend used eight pairs with SwiftShader. Other tests ran concurrently. Run `node site/scripts/test-web-consumer.mjs --measure-controls` to repeat it. These measurements isolate the smaller compiler input in a software renderer. The simulator observations below include different work and show mixed results.

## What changed on screen

| Portrait simulator | Control strips before and after | Recorded rectangles per build | Changed rectangles |
| --- | --- | ---: | ---: |
| iPhone 17, iOS 27.3 | [Before](before/iPhone-17/controls.webp) · [After](after/iPhone-17/controls.webp) | 25 | 0 |
| iPad A16, iPadOS 27.3 | [Before](before/iPad-A16/controls.webp) · [After](after/iPad-A16/controls.webp) | 24 | 0 |
| iPad A16, repeat | [Before](repeat/before/iPad-A16/controls.webp) · [After](repeat/after/iPad-A16/controls.webp) | 24 | 0 |

Read the lossless strips from top to bottom. They show the initial tabs, Search selected, editing, typed text and the return to Guide. The iPad includes a tap outside the field before returning. The selected and returned crops match pixel for pixel within each pair. Both tablet pairs also match after the outside tap. Differences during editing and typing are confined to the caret. The iPhone initially shows a solid bar before and glass after. The repeated tablet pair shows the reverse. The start capture can fall on either side of the transition to live glass.

All six frame reports passed the [native geometry checks](../../../../../../scripts/check-webkit-search) against the recorded SwiftUI [phone](../../../search-apple/phone.json) and [tablet](../../../search-apple/pad.json) references. The checker allows one point on the compared bounds or centers, accounts for the measured keyboard accessory on the phone and requires a central Search hit area at least 44 pt high on the tablet. The counts above include window, Web view and keyboard rectangles. They compare the two Web packages. They do not count SwiftUI controls or establish visual or motion parity.

## Timings in milliseconds

Each cell shows the earlier package followed by the newer one. The first navigation exercises Search expansion. A separate navigation on the same simulator exercises submission of **Lake Cove**. The tests used XCTest taps and keyboard input in a portrait WKWebView with WebGL 2, Xcode 27.3 and macOS 27.3.1 on an M2 Max. The loopback server added no delay. Each run recorded one HTTP 200 response per measured asset across both visits for the renderer module, GLSL and WGSL.

| Simulator and traces | Visit | Interactive to live | Last link to first status | First frame check | Pointer up to selected |
| --- | --- | ---: | ---: | ---: | ---: |
| iPhone [before](before/iPhone-17/startup.json) · [after](after/iPhone-17/startup.json) | First | 2,348 → 1,983 | 1,764 → 1,570 | 101 → 84 | 352 → 218 |
| iPhone | Second | 272 → 441 | 94 → 198 | 4 → 7 | 326 → 214 |
| iPad [before](before/iPad-A16/startup.json) · [after](after/iPad-A16/startup.json) | First | 2,189 → 2,335 | 1,696 → 1,768 | 100 → 233 | 209 → 172 |
| iPad | Second | 268 → 88 | 75 → 32 | 3 → 3 | 132 → 149 |
| iPad repeat [before](repeat/before/iPad-A16/startup.json) · [after](repeat/after/iPad-A16/startup.json) | First | 2,047 → 2,339 | 1,552 → 1,854 | 93 → 76 | 168 → 214 |
| iPad repeat | Second | 201 → 189 | 60 → 52 | 2 → 4 | 149 → 137 |

The 233 ms iPad first frame check fell to 76 ms in the newer package’s repeat. In that repeat the interval from last link to first status still grew by 302 ms relative to the earlier package. The page clock includes scheduling and validation waits. It cannot isolate GPU work or measure presentation on a physical display. In the first iPad baseline, XCTest issued pointer down 23,614 ms after live glass. That wait is outside both the startup and pointer-up intervals above. A separate iPhone trial lacked the required pair of startup traces and is excluded. Physical latency, sustained frame pacing and SwiftUI performance remain unverified.

## Check the saved results

Run from the repository root with Python, Pillow and Node. The commands create two self-contained HTML viewers in a new directory under `target`. They rederive the timing intervals, compare unscaled crop pixels and recorded frames, check asset reuse and verify both JSON comparisons byte for byte.

```sh
set -eu
c=evidence/interaction/convergence/search-mobile/compact/controls
mkdir -p target
out=$(mktemp -d target/controls.XXXXXX)
for side in before after; do
  mkdir "$out/$side"
  cp -R "$c/$side/iPhone-17" "$c/repeat/$side/iPad-A16" "$out/$side/"
done
python3 scripts/view-webkit-startup.py "$out/pair.html" --matched --before "$c/before" --after "$c/after" --report "$out/pair.json"
python3 scripts/view-webkit-startup.py "$out/repeat.html" --matched --before "$out/before" --after "$out/after" --report "$out/repeat.json"
cmp "$out/pair.json" "$c/comparison.json"
cmp "$out/repeat.json" "$c/repeat/comparison.json"
node site/scripts/check-apple-gpu.mjs "$c/validation" --validation-only
```

Two local preview builds produced identical ZIPs with SHA-256 `2e82331f7ad85e0ace73eeedd4e1977021937d71e0be5c442ec2987b1b043ffc`. All 83 manifest checks passed. The 82 runtime and example files in the extracted ZIP matched the newer simulator package. The last command rechecks the [Chromium 161.0.8219.4](validation/chromium-validation.json) and [WebKit 27.2](validation/webkit-validation.json) results from the extracted ZIP on the Mac. Both browsers passed 1,000 restoration checks each across WebGPU and WebGL 2. These are desktop rendering and recovery checks, separate from the simulator timing samples.

For fresh captures, use a new output directory per simulator and package. Run `python3 scripts/check-webkit-search PACKAGE MODEL OUTPUT --profile-startup --cache-assets` with the extracted `glassloom-web` directory and model `iPhone-17` or `iPad-A16`. Keep the four files `startup.json`, `frames.json`, `assets.json` and `controls.webp` for each completed run.
