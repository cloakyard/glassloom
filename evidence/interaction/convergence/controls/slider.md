# Catching the Web slider with another input

A finger could release the slider and a mouse or pen could catch it while it was still raised. Pressure stayed continuous, but the cap changed width by up to 16.15 CSS px at the instant of the second press. Over a stretched end stop the center also moved by up to 5.225 CSS px.

The [slider](../../../../ports/web/media-slider.mjs) now keeps one pressure response and blends the raised dimensions, rail thickness, magnification, dispersion and opacity when the input changes. It also samples the returning spring at the time of contact. That preserves the residual stretch and end tension even if the browser skipped every frame before the second press. The blend uses the configured press duration and allocates its own spring only on a change between pointer and touch geometry.

## What changed

On December 30, 2026 the [replay](../../../../site/scripts/test-slider-handoff.mjs) ran on macOS 27.3.1 with Playwright, a 2× viewport and synthetic touch, pen and mouse events. The baseline was `8b36eff59`. Each row compares 120 standard-motion trials before and after the change. Width and center are the largest absolute steps between two samples taken at the same timestamp.

| Browser | Trials with a jump | Width step, CSS px | Center step, CSS px | Different paths after skipping a frame |
| --- | ---: | ---: | ---: | ---: |
| Chromium 161.0.8219.4 | 70 → 0 | 16.140 → 0 | 5.220 → 0 | 8 → 0 |
| Firefox 162.0.1 | 70 → 0 | 16.150 → 0 | 5.225 → 0 | 8 → 0 |
| WebKit 27.2 | 70 → 0 | 16.140 → 0 | 5.220 → 0 | 8 → 0 |

The test switches input in both directions, including touch to touch and mouse to pen as controls. Each direction runs at the midpoint and beyond the end stop of a 252 CSS px track, in both text directions. The first contact lasts 150 ms. The next press follows after 0, 36, 120, 175 or 280 ms. The 36 ms cases also reverse the handoff while the second press is still rising.

A trial counts as a jump if any numeric channel changes by more than 0.01 in its own units. The largest opacity step fell from 0.52 to zero. Magnification and dispersion each changed by up to 0.1 before the fix and by zero after it. An alpha scan of the rail artwork also stayed continuous. A second run skips the pre-contact paint and compares the sampled paths exactly. Each browser passed 120 further cases with Reduce Motion. The checks include focus, field width, cancellation during the transfer, final value, commit count and idle callbacks.

## Native comparisons and limits

The [iOS and iPadOS 27.3 tap recordings](../../apple-27/slider-retaps/README.md) show a raised cap on each of the 24 immediate re-grips. In each browser all 192 re-grips remained raised when replayed across four frame offsets at simulated 60 and 120 Hz. Both [28-contact return recordings](../../apple-27/slider-returns-0.3/web/README.md) kept the settled label difference within 0.111 pt of the SwiftUI reference. The touch replay tests used the slider from `glassloom-3246624f0903e61b`.

The mixed-input experiment measures geometric continuity and renderer inputs. The shader bevel and profile still switch discretely at the midpoint of the blend. Physical Pencil and trackpad input, displayed pixels during the transfer, frame presentation and a matching SwiftUI mixed-input recording remain unverified.

## Reproduce

From the repository root with the site's Playwright browsers installed, run the following commands. To measure an older build, pass its Web module directory followed by `--measure` to the first command.

```sh
node site/scripts/test-slider-handoff.mjs
node site/scripts/replay-slider-returns.mjs
node site/scripts/replay-slider-returns.mjs --repeat
node site/scripts/replay-slider-returns.mjs --retaps
node site/scripts/test-slider-ownership.mjs
node site/scripts/test-slider-focus.mjs
node site/scripts/test-slider-endpoints.mjs
```
