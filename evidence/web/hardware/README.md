# Glassloom 0.3 on an Apple M2 Max

**Two Web builds are recorded here.** The first timing study refers to `glassloom-d5206039bab890fe`. The [Firefox correction](#firefox-kept-the-previous-frame-when-the-last-lens-disappeared) is included in the next development ZIP, module `glassloom-399bcba0e46238ad`, SHA-256 `003455be9ade716b2fd8999b816d278bc506b1c334ab04d66717d451cf275724`. This revision passed the same [Chromium](revision/chromium-validation.json) and [WebKit](revision/webkit-validation.json) checks. All 2,000 restored frames and 600 additional keyed comparisons matched, including direct source checks on the two empty states. The [Firefox result](firefox-fixed.json) from the extracted ZIP exactly matched the source build. The [repeated timing study](#timing-the-revised-zip) covers the same 52 cases on this revision.

The [headed browser test](../../../site/scripts/test-apple-gpu.mjs) measured the extracted development ZIP `7d685e0921dffbef2769be74da7d2b3c2a67ede4862eab709ca03f6f51dfb844`, module `glassloom-d5206039bab890fe`. It recomputes the package checksums before launching each engine. The comparison used one Mac on macOS 27.3.1 (26C91) with a 3456 × 2234 built-in display at 2×. All input came from Playwright or the page scripts.

| Engine | WebGPU | WebGL 2 |
| --- | --- | --- |
| [Chromium 161.0.8219.4](chromium-validation.json) | Apple, Metal 3, non-fallback | ANGLE Metal Renderer, Apple M2 Max, driver 27.3.1 |
| [WebKit 27.2](webkit-validation.json) | Apple, non-fallback | Apple GPU |

The checks inspect the adapter behind every device request and the renderer string from each WebGL 2 context. Chromium also reports GPU feature status through its browser process. WebKit exposes only the vendor family. Both engines ran with their default GPU settings. The WebGL 2 checks hide WebGPU from the page to exercise the alternate path. The opaque test hides both APIs and verifies a keyboard volume change from 50% to 51% with the glass canvas hidden.

## What the pixels establish

For each browser and backend, the test mounted two intersecting glass surfaces with red and blue foreground patches above a striped backdrop. It sampled both sides and the overlap, reversed the order, clipped the new upper layer and restored the original stack. The lower half of the patches is transparent. There the changed pixels show that the order also affected the refracted image. The final frame had to match the first byte for byte.

Starting on the actual 2× display, each surface changed its rendering scale to 1×, 1.5× and 2× and returned to automatic sizing. This exercises application scaling on a single panel. The separate [budget check](../../../site/scripts/check-surface-scale.mjs) limits the reported texture dimensions, rotates the surface and tests the return from a capped resolution to 2×.

The [recovery test](../../../site/scripts/check-backdrop-reuse.mjs) compares 150 keyed frames per engine and backend with fresh draws. The test checks two rotation frames per cycle plus one panel restore, one tab restore and one page restore. At 100 cycles for each browser and backend pair, all 2,000 first frames matched. Tab visibility and back-forward navigation use simulated lifecycle events. Page restarts must use the first verified shader response, so a second network request fails the test.

The [loss tests](../../../site/scripts/test-gpu-fallbacks.mjs) separately destroy WebGPU devices and use the WebGL context loss extension. A lost device during startup must ignore the late pipeline result. A second loss must leave the opaque control editable. WebGL 2 recovered automatically once and accepted two explicit offline retries. These checks exercise browser APIs, distinct from a physical GPU reset.

## Recovery and memory for the timing build

The [allocation meter](../../../site/scripts/measure-recovery.mjs) in Chromium checks live bytes after each restore. Each backend used 224 buffer bytes. At the measured landscape size, WebGPU used 709,452 texture bytes and WebGL 2 used 758,604. Each returned to its own baseline. The tracked bytes fell to zero on suspension and teardown. These totals exclude driver padding and the swapchain.

| Chromium resident memory | WebGPU active → destroyed | WebGL 2 active → destroyed |
| --- | ---: | ---: |
| Renderer processes | 337.8 → 357.6 MiB | 336.1 → 358.5 MiB |
| GPU process | 142.9 → 143.8 MiB | 144.8 → 146.0 MiB |

These resident sets include browser overhead and shared pages. They come from seven samples per backend of this browser’s processes. Renderer RSS increased during both runs. The test does not establish long-term process memory stability. WebKit checks live handles and release, without Chromium's byte or process instrumentation.

The first run on the timing build was stopped during WebGL 2 recovery under heavy host load. The retained Chromium result comes from a complete rerun. Other browser tests ran during validation, so its first-frame readback measurements are diagnostic. Timing used separate processes.

## Frame results for `glassloom-d5206039bab890fe`

All 3,120 updates produced the requested paints. Each GPU case submitted 60 surface frames. Six opaque cases per browser required no glass submission. No draw or paint occurred across 1,664 idle callbacks.

The table shows update-to-completion p95 in milliseconds for 24 controls, from independent lenses to shared rows. The [Chromium](chromium-timing.json) and [WebKit](webkit-timing.json) reports include the one-control and eight-control cases, opaque baselines, callback intervals and time spent waiting for queue space.

| Browser | Backend | 1920 × 1080 | 3840 × 2160 |
| --- | --- | ---: | ---: |
| Chromium | WebGPU | 18.3 → 13.3 | 18.5 → 13.3 |
| Chromium | WebGL 2 | 18.3 → 17.9 | 18.6 → 16.0 |
| WebKit | WebGPU | 26 → 21 | 26 → 21 |
| WebKit | WebGL 2 | 29 → 34 | 42 → 36 |

Each cell is one run per layout. Sharing also changes the glass grouping. WebKit’s WebGL 2 p95 rose at 1080p with shared rows. Treat these as workload measurements, with no general speed ranking.

## Timing the revised ZIP

The extracted `003455be9ade` ZIP completed all 3,120 requested updates. As before, the 1,664 idle callbacks produced no draws or paints. The reports from [Chromium](revision/chromium-timing.json) and [WebKit](revision/webkit-timing.json) follow the same protocol. Values are p95 milliseconds from update to completion for 24 controls, individual → shared.

| Browser | Backend | 1920 × 1080 | 3840 × 2160 |
| --- | --- | ---: | ---: |
| Chromium | WebGPU | 17.4 → 13.3 | 19.0 → 13.7 |
| Chromium | WebGL 2 | 17.9 → 16.8 | 18.7 → 16.9 |
| WebKit | WebGPU | 27 → 21 | 27 → 23 |
| WebKit | WebGL 2 | 45 → 34 | 39 → 37 |

The WebGPU results favor shared rows on this workload in both studies. For 1080p WebGL 2 in WebKit the order reversed between runs. The correction below affects the empty layer stack. These timings use populated layers and cannot isolate the cost of the correction. The numbers include browser scheduling and exclude physical display latency.

## Firefox kept the previous frame when the last lens disappeared

In headed Firefox 162.0.1, a live WebGPU surface copied its artwork straight into the presentation texture after the last lens was removed. With no layer left, the renderer could return without submitting a command that referenced the output. The [consumer comparison](../../../site/scripts/check-backdrop-reuse.mjs) found a difference at frame 20. The keyed path returned the new backdrop and the fresh path retained the lens. Both paths now compare this frame and a later empty layer stack with their own source artwork.

The [focused check](../../../site/scripts/test-bare-webgpu.mjs) removes the lens over a 419 × 157 solid RGB backdrop and waits for two animation callbacks before each browser screenshot. Two trials also copy the surface immediately, while two avoid any synchronous read until after the screenshot. Each raised lens changed 17,592 channels. In the [earlier build](firefox-before.json) all 17,592 remained different in every screenshot and delayed read. An empty queue submission alone also failed the consumer comparison.

The [revised renderer](../../../ports/web/glass.mjs) uses a load/store pass with no draw to reference the copied output on that branch. It adds one command submission when an unkeyed full-canvas surface draws without any layers. It allocates no new texture. Keyed surfaces, overlays and frames with lenses keep their existing paths. The [revised build](firefox-fixed.json) had zero differing channels after removal on all four screenshots, four delayed reads and two immediate copies. The four active frames still submitted once each. The strengthened comparison rejected the earlier module on frame 20 and matched all 150 WebGPU frames in a one-cycle Firefox replay on `glassloom-399bcba0e46238ad`.

Firefox reports a non-fallback adapter but conceals the WebGPU model. This check covers actual browser screenshots, separately from the two identified hardware paths above. It cannot determine what reached the physical panel.

```sh
node site/scripts/test-bare-webgpu.mjs /path/to/glassloom-web
```

## Measurement boundaries

The [frame harness](../../../site/scripts/measure-frames.mjs) moved a photo one CSS pixel per update behind one, eight and 24 controls. Each browser measured 26 cases at 2×, with 60 updates and 32 idle callbacks per case. The two GPU paths use the overlay with up to three outstanding frames. The timing scenes keep their lenses, so they never enter the changed empty-stack branch. The opaque case has no GPU completion signal from Glassloom.

The update clock starts after waiting for any free slot, before invalidation. The end is the JavaScript observation of WebGPU queue completion or a WebGL 2 fence. The browser timer and scheduling affect that observation. The individual scenes also record wait time, callback cadence, paint, encoding and completion delay. The 3840 × 2160 render area is larger than the display. These runs do not measure physical presentation, sequential input latency, dropped display frames or SwiftUI performance.

One Mac demonstrates two browser engines on one physical adapter. Playwright WebKit is a test build, so shipping Safari, mobile browsers, physical touch, additional GPUs, display changes and hardware failure still need separate tests.

## Repeat

Use a Mac logged into a graphical session with the project’s Playwright versions and the binaries for Chromium and WebKit. Extract the development ZIP and run the following commands from the checkout with a new output directory. Keep the host quiet during timing. The two passes use separate browser processes.

```sh
mkdir -p target/apple-web
for phase in validation timing; do
  for engine in chromium webkit; do
    node site/scripts/test-apple-gpu.mjs /path/to/glassloom-web "$engine" "$phase" \
      "target/apple-web/$engine-$phase.json" || exit 1
  done
done
node site/scripts/check-apple-gpu.mjs target/apple-web
```

Use `node site/scripts/check-apple-gpu.mjs` on any host to check the four recorded reports together. For a local directory from `node ports/web/build.mjs`, append `--build` to the browser command. The archive grader rejects local-only reports. It requires matching package and machine identity, positive adapter evidence on each path, all three scales and automatic sizing, the complete recovery and timing matrices and zero idle draws.

To check the revised ZIP's validation and timing reports together, run the following command.

```sh
node site/scripts/check-apple-gpu.mjs evidence/web/hardware/revision
```
