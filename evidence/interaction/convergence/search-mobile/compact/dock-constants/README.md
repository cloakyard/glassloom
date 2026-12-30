# Does fixing dock flags at compile time help WebGL?

**Keep the current [dock shader](../dock/README.md) for 0.3.** The experiment saved a median 11 ms within first-use pairs on WebKit and 17.15 ms on Chromium. Chromium repeats were usually slower. That leaves little evidence that an extra generator specialization would reliably prevent an opaque Search launch on a phone.

The [probe](measure.mjs) changes a temporary copy of the generated dock fragment. The dock already excludes inactive glass, groups, continuous corners and non-tab bevels. The probe supplies those facts as constants while preserving the moving plate, both appearances and contrast settings. The fragment shrank from 68,255 to 67,869 bytes. The [pixel sweep](../../../../../../site/scripts/test-dock-pixels.mjs) matched all 144 cases in Chromium SwiftShader, with 4,838,400 identical RGBA pixels against each of the general and controls shaders.

## Measured compiler and draw times

Eight alternating pairs per browser ran on an Apple M2 Max, macOS 27.3.1 (26C91), December 30, 2026. [Raw samples](results.json) list elapsed milliseconds through link status and through the first pixel read. Each number below is a median. Paired savings use the difference within each pair.

| Browser and pass | Link, current → fixed | Readback, current → fixed | Paired readback saving | Fixed faster |
| --- | ---: | ---: | ---: | ---: |
| WebKit 27.2 first | 261 → 259 | 430.5 → 418 | 11 | 6/8 |
| WebKit repeat | 29.5 → 29 | 32 → 31 | 1 | 5/8 |
| Chromium 161.0.8219.4 first | 323 → 314.75 | 508.7 → 486.45 | 17.15 | 7/8 |
| Chromium repeat | 27.5 → 28.7 | 30.1 → 31.35 | −2.45 | 2/8 |

Each variant ran in a fresh browser process, then immediately repeated the same program on a new context. To reduce driver cache reuse across pairs, both variants received the same extra coordinate expression per pair. It evaluates to zero for nonnegative canvas heights. The key changes between pairs. Cache misses cannot be confirmed directly.

The timer starts before compiling the vertex and fragment stages. It includes a blocking link check, texture setup, a 2× round button draw and a one-pixel readback. The live Web renderer checks for link completion asynchronously when supported. These desktop draws had no user input. Browser launch, mobile presentation, gesture latency and page loading are outside the measurement. Other host activity can affect times.

## Repeat

Run from the repository root. The offline summary needs Python 3.10 or newer. A fresh measurement uses the site's Playwright Chromium and WebKit installations on Apple silicon. A fresh random key is chosen by default. Passing the recorded key `216610` can reuse cached programs.

```sh
study=evidence/interaction/convergence/search-mobile/compact/dock-constants
python3 "$study/summary.py"
mkdir -p target
node "$study/measure.mjs" > target/dock-constants.json
python3 "$study/summary.py" target/dock-constants.json
```
