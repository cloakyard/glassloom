# Returning from Search on a tablet

Use [five stationary holds](hold/release/README.md) to inspect the trailing edge as it contracts. Compare [four continuous turns](drag/README.md) to see what changes when the finger starts moving, reverses and lifts.

The [full landing replay](#full-landing-and-recovery) now covers the stretch, squeeze and return to rest. The first set of measurements below covers the earlier work to get the selection moving from Search to the first tab while the finger is down. The [earlier build](before.json) kept the marker hidden at the destination through release in all six replays. The [first-leg candidate](candidate.json) starts at x 531.5 with width 49 and keeps the marker visible throughout. That build reached the first tab later and stretched less than the [SwiftUI lens](../../search-apple/back/README.md#the-moving-selection-lens).

The [test](../../../../../site/scripts/test-search-tablet.mjs) uses the packaged Coastline page. Playwright taps Search and then Guide at (304.5, 54), the same slot as Listen on an iPad A16 simulator running iPadOS 27.3. Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2 ran on macOS 27.3.1 arm64 with touch enabled at 820 × 1180 CSS px and 2×. Firefox uses its desktop viewport mode.

## Opaque fallback

Glass rendering is disabled for this comparison to isolate the transformed CSS face.

| First leg | Tap 1 | Tap 2 |
| --- | ---: | ---: |
| Inferred down to release | 66.7 ms | 63.3 ms |
| SwiftUI center passes x 418 | 53.54 ms | 34.41 ms |
| Web center passes x 418 | 48.82 ms | 48.75 ms |
| Mean absolute center difference | 12.02 pt | 18.17 pt |
| Mean absolute width difference | 7.66 pt | 10.77 pt |
| Maximum center difference | 27.13 pt | 51.37 pt |
| Maximum width difference | 24.61 pt | 25.63 pt |
| SwiftUI center / width 66.7 ms after release | 304 / 106 | 302.5 / 107 |
| Web center / width 66.7 ms after release | 315.8 / 81.4 | 317.1 / 81.4 |

The [two XCTest taps](../../search-apple/back/pad/lens.csv) show no touch timestamps. We align pointer down to the first changed Listen lettering and pointer up to the last frame with a separate trailing Search button. After Search opens, the test controls the browser animation clock, pressure callbacks and pointer timestamps. It seeks the marker’s Web Animation at each measured time from down. This makes the flight comparable across engines. Wall-clock event and presentation delays remain unknown.

The table uses one CSS px per point and the largest errors across engines. Halfway times use linear interpolation. The first changed frame obscures an edge, so the test checks launch against the preceding resting bounds and averages only the following 11 or 10 measurable samples through 66.7 ms after release. The JSON records time since down in ms, center x, width and marker opacity. A hidden marker has layout coordinates but no comparable trajectory, so its errors are null.

## Raised lens on WebGPU and WebGL 2

The raised lens stretches beyond the fallback face. On Apple Metal 3 hardware in Chromium 161, it reaches a width of about 96.5 px at 50 ms after release. It then narrows while the SwiftUI lens continues stretching. At 66.7 ms the width gap is 15.6–16 pt, compared with 24.6–25.6 pt in the opaque fallback.

The [first moving build](hardware-before.json) painted before it updated pressure. The WebGPU pass skipped the raised lens on both first positive pressure samples. Its rectangle differed from the end of the same frame by as much as 17.9 px, at very low opacity. In the [revised build](hardware.json), pressure updates before paint. All 21 active samples submitted a raised lens matching the final face within 0.01 px in center x, center y, width and height.

| Submitted geometry | Tap 1 | Tap 2 |
| --- | ---: | ---: |
| First positive sample with a bevel, before → after | 31.7 → 18.4 ms | 23.3 → 8.3 ms |
| Largest same-frame difference, before → after | 7.04 → 0 px | 17.90 → 0 px |
| Center passes x 418 | 49.27 ms | 49.29 ms |
| Center / width 66.7 ms after release | 312.48 / 90.02 | 313.77 / 91.40 |

In WebGL 2 through ANGLE Metal on an Apple M2 Max, the [earlier](webgl-before.json) and [revised](webgl.json) draws matched their WebGPU counterparts in all reported positions, dimensions, opacities and callback sequences. The strict test caught the same stale first tap on the earlier module. Both renderers use Metal here. Matching draw parameters cannot establish that different drivers rasterize the same image.

The hardware probes check the live canvas and wait for GPU work to finish after the replay. Each rebuilds uniform blocks from partial writes and follows each bound block to a tab bevel draw. WebGPU submits once per sampled tick. WebGL 2 has multiple draw calls per tick, so its probe tracks the active glass program and the bound range at each draw, excluding artwork and copies.

The report lists callback names for diagnosis. The test checks geometry independently of those names or their order. A null lens records a plate without a separate bevel. Opacity is the shader input. The SwiftUI scan measures visible optical borders, so the GPU rectangles cannot establish pixel parity. Later compression, long presses, interrupted travel and device latency remain unverified by this replay.

## Reproduce

Install the site’s Playwright browsers. From the repository root, run the following commands. Omit the environment variable for a temporary build from source. The historical comparison requires the unpacked earlier package and skips the flight assertions.

```sh
python3 scripts/check-search-back.py
GLASSLOOM_WEB_PACKAGE=/path/to/glassloom-web node site/scripts/test-search-tablet.mjs --trajectory candidate.json
GLASSLOOM_WEB_PACKAGE=/path/to/earlier/glassloom-web node site/scripts/test-search-tablet.mjs --measure-only before.json
```

The opaque baseline was `glassloom-ce8d5e4c4f8d543e`. The candidate for both first-leg comparisons was `glassloom-ba4d20d544de8c85`. The strict opaque test rejects the earlier build at the visibility check.

The optional hardware commands require Chromium with hardware rendering for the selected API. The WebGL 2 probe disables WebGPU and requires an identifiable renderer. Use `glassloom-fddb01f7b9b04c35` for the first moving build. The strict hardware test rejects that build for stale geometry.

```sh
GLASSLOOM_WEB_PACKAGE=/path/to/glassloom-web node site/scripts/test-search-tablet.mjs --hardware hardware.json
GLASSLOOM_WEB_PACKAGE=/path/to/first-moving/glassloom-web node site/scripts/test-search-tablet.mjs --measure-hardware hardware-before.json
GLASSLOOM_WEB_PACKAGE=/path/to/glassloom-web node site/scripts/test-search-tablet.mjs --webgl webgl.json
GLASSLOOM_WEB_PACKAGE=/path/to/first-moving/glassloom-web node site/scripts/test-search-tablet.mjs --measure-webgl webgl-before.json
```

## Full landing and recovery

In the later `glassloom-0e13aa3f48e8caa2` build the selection grows past its destination, squeezes and then returns to rest. At 118.3 ms after inferred release, the two hardware replays reach 113.57 and 113.45 px wide. The [SwiftUI measurements](../../search-apple/back/pad/lens.csv) give 114 and 113 pt. By 353.3 ms the raised bevel has gone and the plate carries a 67.24 px selection in both runs. Both finish at x 304.5 with width 81. The opaque fallback reproduces the squeeze but remains narrower during expansion.

The comparison uses the same two iPadOS 27.3 taps and input alignment as the earlier flight. Each cell below gives the mean absolute difference in horizontal center / width, in points, across 35 measurable samples per tap **after** the first 66.7 ms following release. The opaque figures use the largest errors across Chromium, Firefox and WebKit.

| Renderer | Tap 1 before | Tap 1 after | Tap 2 before | Tap 2 after |
| --- | ---: | ---: | ---: | ---: |
| [WebGPU before](landing/before-hardware.json) and [after](landing/hardware.json) | 4.35 / 12.10 | 0.91 / 0.83 | 4.13 / 10.94 | 0.89 / 0.77 |
| [WebGL 2 before](landing/before-webgl.json) and [after](landing/webgl.json) | 4.35 / 12.10 | 0.91 / 0.83 | 4.13 / 10.94 | 0.89 / 0.77 |
| [Opaque before](landing/before-opaque.json) and [after](landing/opaque.json) | 4.74 / 12.52 | 1.94 / 4.92 | 4.45 / 11.19 | 1.92 / 4.37 |

The records include all 50 steps per tap. Zero in `ms` marks inferred release. Negative values fall during contact. The test advances every frame, including seven across the two runs where the SwiftUI borders are uncertain after launch. The `full` comparison includes 46 and 45 samples with both edges measured after contact. Across those samples the hardware mean absolute center errors were 3.20 and 4.09 pt. The [early center difference](landing/early.md) still reaches 53 pt on the second tap. The landing result excludes that interval.

The hardware reports retain two rectangles. `lens` follows the raised bevel draw. `plate` follows the selection wash from its transformed canvas fill through the uploaded texture, binding and foreground draw rectangle. The wash clips at the ends of the plate. An idle tick (`draw` equal to zero) keeps the prior geometry. A null channel means that layer has no separate selection. While both are present the comparison uses the larger opacity parameter as a proxy for the dominant shape, with ties going to the bevel. The parameters omit pigment and lighting, so the result measures geometry and cannot determine a blended pixel boundary. The opaque report uses the CSS face alone.

The controlled timeline delivers the finish event on the first sampled tick at or past the Web Animation duration. Three extra ticks at 1200, 1217 and 1234 ms from contact check the final selection and idle state. Native samples end at 651.7 and 666.7 ms after inferred release. These observations cover the recorded taps. Holds, physical devices, interrupted returns and compositor latency remain separate checks.

### Replay the landing

Use the unpacked `glassloom-ba4d20d544de8c85` package for the baseline. The strict commands check the initial flight and the landing. Hardware remains opt-in. The measurement commands collect older runs without enforcing the new error limits.

```sh
export GLASSLOOM_WEB_PACKAGE=/path/to/current/glassloom-web
node site/scripts/test-search-tablet.mjs --landing --trajectory opaque.json
node site/scripts/test-search-tablet.mjs --landing --hardware hardware.json
node site/scripts/test-search-tablet.mjs --landing --webgl webgl.json
export GLASSLOOM_WEB_PACKAGE=/path/to/baseline/glassloom-web
node site/scripts/test-search-tablet.mjs --landing --measure-only before-opaque.json
node site/scripts/test-search-tablet.mjs --landing --measure-hardware before-hardware.json
node site/scripts/test-search-tablet.mjs --landing --measure-webgl before-webgl.json
```

## Checking the release between frames

After correcting [the release sample](../../desktop/ordinary/README.md#release-between-frames),
the same two recordings were replayed on `glassloom-ee23b82b94815bfd`.
On [WebGPU](landing/revised-hardware.json) and
[WebGL 2](landing/revised-webgl.json) the late mean absolute center
errors were 0.92 and 0.89 pt. Width errors were 0.83 and 0.78 pt.
The [opaque fallback](landing/revised-opaque.json) still expands less. We regenerated this report from the original package after finding a phone edge log under its name. The [receipt checks](../../../../../scripts/test_tablet_repeats.py) now verify every landing report against its iPad timestamps, columns, engines and measured errors.
The largest early center miss remained 53.06 pt.

## Slower expansion during travel

[Four iPad taps and two additional trials](repeats/README.md#width-at-the-same-position) showed the same excess width at matching positions. The new response reduced that error on both sets. On the original two taps, late mean width error fell to 0.78 and 0.76 pt on [WebGPU](landing/transit-hardware.json) and [WebGL 2](landing/transit-webgl.json). Late center errors remained 0.92 and 0.89 pt. The [opaque fallback](landing/transit-opaque.json) stayed unchanged. [Held presses](hold/README.md) reached their widest sampled poses at the same times as SwiftUI. Travel time still differs in both directions. The [timing diagnostic](repeats/README.md#separate-timing-diagnostic)
also distinguishes an app callback from a displayed frame.
