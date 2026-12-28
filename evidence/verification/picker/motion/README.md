# Segmented picker animation work

A finger can raise a stationary face and then move it at a constant height. A keyboard or host change can move the face without raising it at all. The [Web picker](../../../../ports/web/picker.mjs) sets both inline values on its first paint. Later frames write just the values that changed. Emphasis, optical invalidation and selection still follow the same samples.

## Interaction

The [browser replay](../../../../site/scripts/test-picker-motion-work.mjs) compared `glassloom-3cdaa689081ee937` from `c51a30c86` with `glassloom-78dd983b3ef23dc2` on December 29, 2026. The host was an Apple M2 Max running macOS 27.3.1 (26C91). Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 each ran 16 sequences in a 390 × 844 viewport at 2×. Each sequence used synthetic touch in one writing direction, either standard or reduced motion, release or cancellation, and a virtual 60 or 120 Hz display clock.

Each grip starts with a half-second hold, traverses the strip three times with two reversals, then settles for a second. The last second changes the binding, including two updates before the same paint. All 17,280 samples matched across [48 paired sequences](traces.jsonl). The trace hash covers both inline values, computed face geometry and color, lens bounds, frame requests, surface wake count, edit count, focus, tab stops and the checked, pressed and emphasized options. The test also rejects early commits, stale landing positions and cleanup failures.

| Calls to set a CSS property | Previous | Revised |
| --- | ---: | ---: |
| Position during grip and release | 4,398 | 3,978 |
| Lift during grip and release | 4,398 | 816 |
| Position during binding changes | 936 | 936 |
| Lift during binding changes | 936 | 0 |
| Total | 10,668 | 5,730 |

This removes 4,938 repeated calls (46.3%). Some browsers can discard duplicate writes internally, so these counts do not indicate how many layouts or paints were saved.

## Host updates

The [timing fixture](measure.mjs) uses the browser clock to time synchronous work on 32 segmented controls over 3,600 virtual 120 Hz ticks. Six rapid changes alternate between the first and last options followed by time to settle. The cycle repeats 18 times. Each implementation delivered 53,568 animation callbacks per batch. We excluded four warm-up pairs, alternated execution order and measured 16 pairs per browser per run.

| Browser | [First run](cpu1.jsonl) median ms | [Repeat](cpu2.jsonl) median ms | Median paired reduction in each run |
| --- | ---: | ---: | ---: |
| Chromium | 47.7 → 37.35 | 46.9 → 37.3 | 21.8%, 21.3% |
| WebKit | 64.5 → 42.0 | 67.0 → 43.0 | 36.2%, 36.1% |
| Firefox | 112.5 → 78.5 | 87.5 → 65.0 | 31.8%, 25.9% |

The revised implementation finished sooner in 94 of 96 pairs. Each saved tuple holds previous elapsed milliseconds, revised elapsed milliseconds and callback count. No geometry reads or frame captures are requested during timing. These results cover JavaScript and synchronous DOM work. Physical touch latency, GPU rendering, power consumption and display cadence remain unmeasured.

## Native comparison

The revised module reproduced the [24 interruption sequences](../../picker-parity/escape/after.json). A separate [WebGL 2 replay](../../picker-parity/README.md) used the recorded SwiftUI iPhone 17 and iPad A16 contacts from iOS and iPadOS 27.3. The 60 frame comparisons retained the previous maximum center error of 8.16 pt during travel, maximum width error of 3 pt and largest mean RGB error of 8.47 levels.

We ran the WebGL 2 replay twice per package. The reported frames and keyboard states matched for all three engines. In each pair, 59 of 60 screenshots were pixel-identical. On Chromium's standard iPhone path the first pair differed by one channel level in 1,554 pixels before release, and the second pair by one level in ten pixels during the hold. Repeating each package against itself reproduced those same two differences, one in each package.

## Reproduce

Build each checkout with `node ports/web/build.mjs "$output"` into a separate directory. Set `previous` and `current` to those directories. Run from the revised repository root with the site's browser dependencies installed.

```sh
node site/scripts/test-picker-motion-work.mjs "$current"/glassloom-* "$previous"/glassloom-*
node evidence/verification/picker/motion/measure.mjs "$previous"/glassloom-* "$current"/glassloom-*
node site/scripts/test-picker-interruptions.mjs "$current"/glassloom-* | diff -u evidence/verification/picker-parity/escape/after.json -
GLASSLOOM_WEB_PACKAGE="$current" node site/scripts/test-picker-parity.mjs target/picker-motion
python3 scripts/verify-picker-parity.py --web target/picker-motion
```
