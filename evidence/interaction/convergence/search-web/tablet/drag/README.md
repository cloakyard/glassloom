# Holding and reversing across the iPad tab bar

In Coastline, tap Search. Press Guide for 300 ms, sweep through Route to Saved, pause, then slide back to Route and lift. The open page stays visible during the drag. The landing selects Route once. On the [SwiftUI bar](../../../search-apple/drag/README.md), the same three positions are Listen, Saved and Places. The page remains on Explore until release and ends on Saved.

The trailing edge of the [held lens](../hold/release/README.md) is still moving inward at pickup. The Web dock now lets that contraction finish as it transfers pressure into the sweep. A slower pickup leaves less space between the grip and the finger. A fast stroke can still pull ahead. Hit targets and the selected page stay fixed until release. The same response applies to ordinary wide tab docks.

The [timed follow-up](timed/README.md) uses eight new turns with the positions and delivery times recorded by the app. It also replays the four original turns below, using the same inferred clock to isolate the effect of the new spring.

## Inspect a turn

From the checkout, use Python 3 with Pillow and NumPy.

```sh
python3 scripts/check-search-drag.py
python3 scripts/check-tablet-drag.py --viewer target/search/drag.html
```

Open the HTML file offline. Choose a recording, switch between **Center** and **Width**, and scrub from **Listen** to **Places**. The SwiftUI crop below the spans shows the recorded frame. Step across the reversal or jump to **Lift** to inspect the final selection. Expand the table to see mean errors by phase. Blank contour samples stay unscored. The viewer keeps the corresponding images.

## Results

Xcode 27.3 drove two continuous synthetic touches on each of two disposable iPad A16 simulators with iPadOS 27.3, light appearance, portrait, 820 × 1180 pt at 2×. The slower path took 1,180 ms and the faster path 740 ms. Chromium 161.0.8219.4 ran the packaged Coastline page on macOS 27.3.1 with Apple M2 Max graphics. The [previous WebGPU](previous.json) package was `glassloom-8bb8b2bd99fa8b2d`. Both [WebGPU](webgpu.json) and [WebGL 2](webgl.json) used `glassloom-7bc8dc7574fb4452` for the new comparison.

Each cell shows mean absolute error in points from the SwiftUI outline. Each phase includes its last frame. The outward phase starts after the initial hold and includes the pause before reversal. The reverse phase ends at inferred lift. The final row includes every measured frame after lift, including the first 66.7 ms.

| Phase | Paired frames | Previous center → current | Previous width → current |
| --- | ---: | ---: | ---: |
| Launch and hold | 85 | 18.58 → 18.40 | 6.63 → 6.11 |
| Outward | 80 | 11.67 → 5.51 | 11.54 → 5.14 |
| Reverse | 68 | 4.44 → 4.43 | 6.83 → 6.83 |
| After lift | 220 | 3.11 → 3.11 | 2.12 → 2.12 |

Both outward means improved on every take. The worst outward width miss fell from 31.58 to 13.13 pt. The largest outward center miss remains 26.93 pt. The reverse still misses center by up to 19.41 pt. The two GPU backends agreed at the recorded precision. Both packages issued 426 submissions across the four WebGPU replays. No tick needed more than one submission, and the final idle checks found no pending callbacks or draws. This measures work per sampled tick. It leaves GPU duration, physical display cadence and input latency open.

The [opaque fallback](opaque.json) also reached Route once in each replay in Chromium, Firefox 162.0.1 and WebKit 27.2. Its outward mean width errors were 12.96–18.70 pt. The CSS face lacks the extra expansion supplied by the glass layer.

## Timing limitations

The native trace has 513 frames, including static lead-ins and the first changed frames before inferred down. The Web comparison scores the 453 pairs with a resolved native outline after inferred down. Zero is the last frame with the detached Search button. Subtracting the prescribed touch duration aligns both turns [more closely than using first changed ink](../../../search-apple/drag/README.md#aligning-a-replay). But the first changed ink is 15–45 ms earlier. On the first slow take, at 13.3 ms from inferred down, SwiftUI was already at x 380.5 while Web was at 519.25. This 138.75 pt launch miss remains in the table. Record actual contact timestamps before attributing it to animation speed.

The [browser replay](../../../../../../site/scripts/test-search-tablet.mjs) taps Search and sends synthetic touch pointer events along piecewise linear paths between the equivalent Web slot centers. Each segment has enough equally spaced samples to keep intervals at or below 1/120 s. The actual path delivered by XCTest is unknown. Video timestamps step the browser animation and pressure callbacks. The higher opacity layer supplies the visible Web span, with the raised lens winning ties. These geometry comparisons cannot establish pixel equivalence. Use the [separate touch test](../hold/README.md#interrupted-drag) for browser gesture routing, interruption and cancellation.

## Replay a new build

After installing the site dependencies, run from the checkout. The first command checks all three opaque engines. The live GPU commands require a hardware adapter.

```sh
node site/scripts/test-search-tablet.mjs --drag
mkdir -p target/search/current
node site/scripts/test-search-tablet.mjs --drag --hardware target/search/current/webgpu.json
node site/scripts/test-search-tablet.mjs --drag --webgl target/search/current/webgl.json
python3 scripts/check-tablet-drag.py --compare target/search/current --viewer target/search/current.html
```

To test an extracted ZIP, set `GLASSLOOM_WEB_PACKAGE` to its `glassloom-web` directory before running the browser commands. The offline verifier rechecks the native clock, layer handoff, measured errors, GPU agreement, improved outward motion on all four runs and the final resting selection against the saved baseline.
