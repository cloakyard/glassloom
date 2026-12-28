# Aperture and packaged WebKit replay

On December 28, 2026, Xcode 27.3 ran the [showcase UI tests](../../../reference/web-editor/ShowcaseTests.swift) on two fresh simulators. Both UTM guests stayed stopped. Each simulator shut down and was deleted before the next boot. The Mac was an Apple M2 Max running macOS 27.3.1. Both tests passed on each simulator on the final run.

| Simulator | Portrait WebKit view | Landscape width | WebGL 2 cases | Context restoration | Idle draws | Readback p95 |
| --- | --- | ---: | ---: | --- | ---: | ---: |
| [iPhone 17, iOS 27.3](iPhone.json) | 402 × 778 at 3× | 750 pt | 6/6 | Passed | 0 | 19 ms |
| [iPad A16, iPadOS 27.3](iPad.json) | 820 × 1128 at 2× | 1180 pt | 6/6 | Passed | 0 | 18 ms |

## What ran

XCTest held the center of the Clear circle for 300 ms, dragged it left and down and checked displacement in both axes. It selected Blue hour, Regular and Tile, changed the Show grid switch, played and paused motion, rotated to landscape, checked the three choices, returned to portrait and reset the lens. The settings panel reported WebGL 2. The first iPad replay read a transitional viewport and a later screenshot caught the rotation in progress. The final test waits for three matching frame observations after the orientation changes and checks each image’s aspect ratio against the WebKit viewport.

| State | iPhone | iPad |
| --- | --- | --- |
| Whitewater with the Clear circle | [Portrait](iPhone-whitewater.webp) | [Portrait](iPad-whitewater.webp) |
| Blue hour after a drag, with Regular, Tile and the grid | [Portrait](iPhone-blue-hour.webp) | [Portrait](iPad-blue-hour.webp) |
| Selection after rotation | [Landscape](iPhone-landscape.webp) | [Landscape](iPad-landscape.webp) |

The previews are downscaled WebP copies of XCTest attachments with the recorded orientation applied. The device replay used the extracted Glassloom Web ZIP, separate from the single-file Aperture demo. It reversed two partially overlapping layers, verified the clipped face and restored the original pixels at automatic scale, 1×, 1.25×, 1.5×, 2× and automatic scale again. Both views resumed and recovered after forced WebGL context loss. An injected drag moved the enabled HTML slider with the glass canvas hidden. The p95 column includes pixel readback for 30 frames. It cannot establish GPU speed, display latency or physical touch response.

**WebGPU was unavailable on both simulators.** WebKit exposed the API and returned no compatible adapter. The driver reports this exact limitation separately. An unexpected API error, a WebGL 2 failure, failed restoration, missing results or a stuck opaque control fails the replay. The offline Chromium SwiftShader device test passed twice with both renderers and twice with neither. The [separate software report](chromium-software.json) passes the strict checker with both WebGPU and WebGL 2. Its fallback adapter cannot establish device performance. Mobile hardware, mixed touch and trackpad input, VoiceOver speech and matched SwiftUI video comparisons are still open.

Independent `scripts/check-springs` replays on each simulator compared 2,480 SwiftUI samples with Rust and Web. The largest position errors were 0.000000337 pt and 2.14 × 10⁻¹⁴ pt or less, respectively. The spring equations alone cannot verify when a control begins tracking, changes shape or appears on screen.

## Repeat on a Mac

Install Xcode, its iOS 27 simulator runtime, XcodeGen, Node and the site dependencies. Use a fresh destination. The package command checks the [consumer report](../../web/consumer.json). The driver verifies package checksums and serves only the two test pages over loopback.

```sh
npm --prefix site ci
npm --prefix site run build:aperture
run=$(mktemp -d)
python3 scripts/package-web "$run"
unzip -q "$run"/Glassloom-Web-*.zip -d "$run"
for family in iPhone iPad; do
  python3 scripts/check-webkit-editor "$run/glassloom-web" "$family" \
    --showcase target/Aperture.html --captures "$run/$family" || break
done
```

Recheck the archived simulator results from a checkout with `python3 scripts/device_report.py --simulator evidence/interaction/refresh/iPhone.json evidence/interaction/refresh/iPad.json`. With the extracted package available, add `--package "$run/glassloom-web"` to compare the module and checksum list.

The `DeviceJSON` line contains the results. Each attachment manifest maps exported filenames to the three named states. Omit both optional flags to run the original Field Notes editor test. The tested Web module was `glassloom-5357a2689140a37d`. SHA-256 digests follow.

| File | SHA-256 |
| --- | --- |
| Aperture.html | `e27daad14668e99c2ed6dfcfc244d29dd80e92bf770ba0e4f9d6d58ae69f3e05` |
| Glassloom-Web-dev-3171f38020b0.zip | `3171f38020b0f73a5fd0d31cf654b2308633c595737b5d8dc603c2530c13d9f0` |
