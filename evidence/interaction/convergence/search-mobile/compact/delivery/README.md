# Loading glass while Search is usable

The [next experiment](../parallel/README.md) also starts generated GLSL in parallel and controls cache reuse on both visits.

In this earlier build the renderer module and shader source start loading together after a surface acquires its WebGL 2 context. The [WebGL startup test](../../../../../../site/scripts/test-dock-startup.mjs) holds both responses until both requests arrive. The previous build failed that test. The current build also verifies that a failed import releases the pending shader request, a rejected shader reports its own error, and an unavailable context starts neither download.

## First visit

The loopback server delayed each response for `webgl.mjs` and the original WGSL by **800 ms**. This build still waits for the renderer module before fetching generated GLSL. On the first visit all four runs fetched both delayed assets. Overlapping the two requests removed roughly one injected delay. A local or cached launch can gain much less.

| Simulator and trace | Overlap | Context to compile | Link to first status | Frame validation | Interactive to live | Lift to selected |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| iPhone 17 [before](before/phone.json) | 0 ms | 1,627 ms | 1,481 ms | 89 ms | 3,411 ms | 132 ms |
| iPhone 17 [after](after/phone.json) | 813 ms | 823 ms | 1,402 ms | 84 ms | 2,564 ms | 131 ms |
| iPad A16 [before](before/pad.json) | 0 ms | 1,635 ms | 1,332 ms | 85 ms | 3,314 ms | 137 ms |
| iPad A16 [after](after/pad.json) | 810 ms | 826 ms | 1,324 ms | 85 ms | 2,482 ms | 134 ms |

The [test host](../../../../../../reference/search-web/SearchWeb.swift) reads page resource timing. Overlap is the intersection of the module and source request intervals. Context to compile starts when the canvas returns WebGL 2 and ends at the first shader compilation call. Interactive to live starts when the Search button accepts input and ends when the page reveals the glass canvas. It includes setup work outside the other columns. Physical presentation can happen later.

Search received the first press 297 ms before live glass on the revised phone run and 334 ms after live glass on the tablet. The first [post-draw check](../draw/README.md) still took 84–85 ms. An experimental hidden draw shortened that call but shifted the pause to other driver work. The shipped path keeps the original error checks and performs no extra warmup draws.

## Repeat visit and visual checks

On the second visit, both previous runs used cached responses. Both revised runs revalidated the assets with HTTP 304 responses and paid the injected delay once. Time to live glass from an interactive bar was 257 versus 969 ms on the phone and 160 versus 914 ms on the tablet. These visits had different cache conditions. The [repeat with matched cache policies](../parallel/README.md#returning-to-search) isolates the second navigation.

The [phone](after/phone-frames.json) and [tablet](after/pad-frames.json) kept all 49 recorded accessibility rectangles. The [phone crops](after/phone.webp) and [tablet crops](after/pad.webp) matched [their earlier phone](before/phone.webp) and [tablet](before/pad.webp) rows exactly in nine of eleven states. The two typed rows differed within the insertion caret, a 2 × 21 pt rectangle on each screen. Crops show the first visit only. Both versions submitted Lake Cove with the system keyboard on the second visit.

The extracted preview passed 1,000 restoration checks each in [Chromium](validation/chromium-validation.json) and [WebKit](validation/webkit-validation.json) on the M2 Max. These exercise both WebGPU and WebGL 2. They check recovery and rendering order separately from timing.

The [browser handoff test](../../../../../../site/scripts/test-search-modality.mjs) waits to deliver the shader until Search is already editing. At 402 and 820 CSS px, Chromium kept the field focused, the text and backward selection intact and the controls in place. A held Return submitted once. The test uses browser-routed touch and keyboard input.

## Reproduction

Xcode 27.3 on macOS 27.3.1 ran portrait XCTest touch and software keyboard input in fresh iOS 27.3 and iPadOS 27.3 simulators. The previous package was `glassloom-64f49e0370e16530` and the revised package was `glassloom-c5769f7b7e24dc94`. The revised package includes the Search input fixes. Its 82 runtime and example files matched the extracted ZIP with SHA-256 starting `f68a5d2fda57`. Both new ZIPs matched byte for byte and all 83 checksums passed. Each build ran once per model with two navigations. The phone ran the previous version first and the tablet ran the revised version first. The host was busy. These observations do not establish hardware latency, refresh rate or parity with SwiftUI.

From the repository root, open the saved comparison offline with Python and Pillow installed.

```sh
mkdir -p target
python3 scripts/view-webkit-startup.py target/Startup.html
python3 -m unittest scripts.test_webkit_search
node site/scripts/test-webkit-startup.mjs target/Startup.html
```

For a new comparison set `GLASSLOOM_WEB_PACKAGE` to an extracted preview or a fresh Web build. Capture both devices in new folders on a Mac with the simulator runtime and XcodeGen. The following example compares a new run to the saved previous build. Pass `--before` with another parent directory to compare two local builds.

```sh
for model in iPhone-17 iPad-A16
do
  scripts/check-webkit-search "$GLASSLOOM_WEB_PACKAGE" "$model" "target/new/$model" --profile-startup --delay-assets-ms 800
done
python3 scripts/view-webkit-startup.py target/Comparison.html --after target/new
```

Omit `--delay-assets-ms` to measure local delivery. The automated viewer check expects the saved comparison. Use the HTML and the two new `startup.json` files to inspect a local build.
