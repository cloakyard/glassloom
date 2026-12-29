# Starting an interactive Inbox session

Six of eight fresh launches had a first-swipe callback gap above 25 ms. With the updated inspector, none of the eight did. All 48 swipes opened the intended action tray. Chromium used the same packaged component in both groups. These results measure headless inspection on one Mac.

## Time to inspect the first gesture

The [paired measurements](samples.jsonl) include two runs per configuration. Each table entry gives the two results in milliseconds. The last column adds the time to load the document to the time for the first command, including its 600 ms trace and final checks. It excludes Chromium process launch. The second round reversed both the configuration order and the order of the two inspectors.

| Renderer | Longest callback gap before | Longest gap after | Load before → after | Load plus first command before → after |
| --- | ---: | ---: | ---: | ---: |
| Solid | 1511.2 / 1503.9 | 18.3 / 18.5 | 451 / 456 → 217 / 206 | 3120 / 3119 → 1028 / 1024 |
| Software WebGPU | 778.8 / 790.9 | 18.9 / 18.3 | 2202 / 2069 → 1191 / 1165 | 3788 / 3657 → 1993 / 1972 |
| Software WebGL 2 | 685.2 / 676.9 | 18.5 / 19.2 | 2110 / 2143 → 1030 / 1078 | 3590 / 3622 → 1898 / 1961 |
| Apple GPU WebGPU | 18.6 / 18.1 | 18.8 / 17.9 | 291 / 279 → 278 / 280 | 1098 / 1090 → 1085 / 1092 |

The [interactive inspector](../../../../docs/agent-protocol.md#keep-the-app-warm) moves page rasterization and 2D canvas work to the CPU in software sessions. WebGL 2 uses SwiftShader for WebGL. A fresh document waits for work already submitted on the configured glass canvas. The load times above include the measured queue or fence wait. Software WebGPU spent 840.1 and 822.6 ms in this wait. Solid has no glass queue. Hardware launch flags and the virtual clock matrix are unchanged.

## What the shorter gaps revealed

Both first WebGL swipes still stepped about 26 CSS px in one interval. After a delayed lift, the face moved backwards by 8.395 and 8.883 CSS px. The old release sampled an earlier time than the last paint. The [delayed release test](../../swipe-motion/late-lift/README.md) isolates that defect.

A [second series](after-lift.jsonl) with the corrected release on `glassloom-fc02c3341c1ba04b` opened the tray on all 24 swipes without any backward step or callback gap over 25 ms. **All 24 still crossed the 16 CSS px forward step diagnostic**, up from two of 24 immediately after the inspector change. The largest step was 25.969 px. Review the forward travel against matched iPhone and iPad input before drawing a conclusion about fluidity. The original [isolated hardware delay](../README.md) did not recur here. Two repeats cannot rule it out.

A [final replay](final.jsonl) on `glassloom-4c19128f4a2a2198` included the focus changes. All 24 gestures opened the row, the longest callback gap was 19.2 ms and the largest forward step was 25.710 CSS px. Each gesture still exceeded the distance diagnostic. No sample reversed direction. The two follow-up series ran during local validation and are separate from the paired comparison.

## Pixel check

In a separate [comparison](pixels.jsonl) both Apple GPU frames matched exactly. Each 780 × 1040 software frame differed. Mean absolute RGB errors ranged from 0.201 to 0.215 on a 0–255 scale. At most 1,087 pixels per frame had a channel difference greater than eight, with a peak difference of 61. Keep the same raster configuration for pixel comparisons. These snapshots isolate the inspector change and predate the [swipe focus fix](../../swipe-motion/focus/README.md).

## Reproduce

On December 29, 2026 the test used macOS 27.3.1, Apple M2 Max, headless Chromium 161.0.8219.4, a 390 × 520 viewport at 2× and emulated touch. Hardware runs verified a non-fallback Apple `metal-3` adapter. After [browser setup](../../../../docs/agent-inspection.md#first-replay), run the [benchmark](bench.mjs) from the checkout root. Each process receives the same [three strokes and two reset taps](../replay.jsonl). Each stroke records [time, x] pairs in ms and CSS px, plus [type, event time, observation time, next row] for input events.

```sh
study=evidence/verification/inspection-motion/startup
node "$study/bench.mjs"
```

For the paired comparison, use two directories with matching Web and Inbox sources. The recorded pair used the package from `3683b2191` (`glassloom-89e6c7f95707ad2f`) and the inspector change from `5f3a994e7`. The [pixel test](pixels.py) also needs Python with Pillow. The following commands use temporary copies and the installed browser dependencies.

```sh
root=$PWD
work=$(mktemp -d)
for copy in before after; do
  mkdir "$work/$copy"
  git archive 3683b2191 site/scripts examples/inspect LICENSE shaders ports/web crates/glassloom/src/calibration.rs | tar -x -C "$work/$copy"
  ln -s "$root/site/node_modules" "$work/$copy/site/node_modules"
done
git archive 5f3a994e7 site/scripts/inspect | tar -x -C "$work/after"
(cd "$work/after" && node "$root/$study/bench.mjs" "$work/before")
(cd "$work/after" && python3 "$root/$study/pixels.py" "$work/before")
```

The benchmark measures callback timing and DOM bounds. GPU duration, actual screen presentation, physical touch and mobile Safari timing remain unverified.
