# Resizing and scrolling the default glass shape on Web

The default glass layer follows the shorter side of its host. It has no independent action, spring, focus stop or accessibility label. This study checks the [real shapes page](../../../../site/src/pages/showcase/shapes.astro) when the short side changes and when the entire page scrolls. The [moving backdrop study](../continuous/README.md) and [settled comparison](../response/README.md) measure what moves inside the glass.

## Geometry and host behavior

On December 29, 2026, the [capture](check.mjs) ran on macOS 27.3.1 (26C91). Headless Chromium 161 used software WebGPU, Firefox 162 used WebGL 2 and WebKit 27.2 used WebGPU. Each engine ran at 1× and 2× with light appearance and again with dark appearance and reduced motion. The [manifest](scripts.json) records the scripts served to these browsers.

The [SwiftUI reference](Masks.swift) draws the actual path of DefaultGlassEffectShape at the same sizes. This is an offscreen geometry test. It has no window activation, material or appearance dependency. The [grader](verify.py) uses the desktop [glass mask](../../../../scripts/verify-shapes.py) on the teal backdrop. It locates the lighter face at half the green-channel increase measured at center. An absolute color change would also count the dark shadow outside the face. A 1× pixel covers four cells on the 2× reference grid. Each intersection over union must exceed 96%, both on this grid and against a SwiftUI path rasterized at the browser's own scale.

| [Lowest overlap](results.json) across eight sizes | 1× Web against 2× SwiftUI | 1× against 1× | 2× against 2× |
| --- | ---: | ---: | ---: |
| Light | 98.628% | 99.027% | 99.711% |
| Dark | 98.033% | 97.949% | 99.353% |

- A tap selected Tall. Reverse Tab reached Wide, with Option in WebKit. Space used the existing size action with [additional arguments](sizes.json), including 65 × 64, 64 × 64 and 64 × 65. All 96 distinct comparisons passed. All 12 returns to 128 × 64 restored every pixel.
- The host stayed focused and pressed throughout. The artwork returned an empty accessibility snapshot. Each 112 CSS px wheel scroll preserved the tile at the new position and after returning to the original offset. Sampled lens coordinates stayed fixed relative to the document.
- In Chromium, six browser-routed 20 px moves began at the lens center. Each touch used a 32 ms event interval, including the final release. Four glass and four opaque runs transferred to page scrolling through a trusted pointer cancellation. All ended with a trusted touch end. The page moved another 98 px with glass and 97 px with the opaque fallback after lift. The stopped and restored tiles exactly matched their respective starting pixels. The longest callback gaps were 16.8 ms with glass and 300.1 ms in one opaque run. These traces measure scroll ownership and position. They cannot establish display cadence or hardware latency.

## Limitations and counterexamples

[Negative controls](test_replay.py) reject an early Firefox capture at a fractional document offset that displaced the crop by one pixel, and a wheel recording that ended after only three callbacks. The current capture aligns the page to whole CSS pixels before taking a crop and waits for stable frames.

Two earlier Chromium runs with the driver's own timestamps reversed after lift. The [light](rejected/free-light-2.json) and [dark](rejected/free-dark-1.json) recordings include gaps of 500 and 167 ms. The checker rejects both. Supplying timestamps holds the requested input speed constant while allowing the browser to route each contact and run its own momentum. A [blank page](timing.mjs) with no Glassloom code did not reproduce the reversals in [eight probes](controlled.jsonl), including delays in the driver and the page. The cause remains open.

In a [free-running repeat](host.mjs) on the same Web page in light mode at 2×, all [eight gestures](host.jsonl) scrolled forward without reversing. The four WebGPU gestures stopped at 249–252 px and the four opaque gestures at 247–253 px. The longest gap was about 17 ms. Keep heavily delayed input, physical touch and trackpad inertia, non-Chromium touch scrolling, screen reader speech and native presentation timing open. The path comparison covers the shape only. It makes no claim about exact shading on these extra sizes.

## Reproduce

From the repository root with NumPy and Pillow, run the recorded comparisons and negative controls.

```sh
d=evidence/verification/shapes/scroll
python3 "$d/verify.py"
python3 "$d/test_replay.py"
python3 scripts/verify-default-sweep.py --check-recorded
python3 scripts/verify-default-motion.py --check-recorded
```

For fresh measurements, install the site's Playwright browsers and serve the built site locally. Use a new output directory on a Mac with SwiftUI glass support.

```sh
export SITE_URL=http://127.0.0.1:4321
out=$(mktemp -d)
xcrun swift "$d/Masks.swift" "$out"
node "$d/check.mjs" "$out"
python3 "$d/verify.py" "$out"
node "$d/host.mjs" > "$out/host.jsonl"
node "$d/timing.mjs" > "$out/controlled.jsonl"
```
