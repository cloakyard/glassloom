# Measuring each dock slot once per draw

The [shared Web lens](../../../../ports/web/dock-lens.mjs) takes one viewport rectangle per visible button at the start of a draw. The texture key, label painter, switch spring and pointer focus share it. The key tracks positions relative to the bar on a 1/64 CSS px grid. Painting uses the full fractional coordinates. Measurements expire at the end of that draw.

## Layout work

On December 29, 2026 the [browser test](../../../../site/scripts/test-dock-measure.mjs) mounted three tabs or a three-choice dock picker in Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 on macOS 27.3.1 (26C91), Apple M2 Max. Each engine ran in both writing directions at 390 CSS px in light appearance and 820 CSS px in dark, at 2× with a 1.125× ancestor scale.

Each trial drew 40 stationary selections while translating the entire host, then drew 40 changes of destination during a synthetic touch drag. The instrumented calls counted only reads of the three buttons' `offsetLeft`, `offsetTop`, `offsetWidth`, `offsetHeight` and `getBoundingClientRect()` inside the plate material. Counts exclude input handling, glyph ranges, outer bar and moving lens measurements.

| Observation in 24 trials | [Before](before.jsonl) | [After](after.jsonl) |
| --- | ---: | ---: |
| Slot geometry reads during 960 draws with a stationary selection | 11,592 | 2,880 |
| Slot geometry reads during 960 drag draws | 13,464 | 2,880 |
| Texture paints with a stationary selection | 24 | 24 |
| Texture paints while alternating destinations | 960 | 960 |
| Drags committing only the final destination on release | 24 | 24 |
| Fractional movement matching fresh artwork and returning to the original pixels | 0 | 24 |

Across the two sequences the number of geometry reads fell by 77.0%. Browser APIs have different costs. These counts cannot establish a change in CPU time, forced layouts, frame rate or display latency.

## A stale texture during small moves

Moving just the button group by 0.375 CSS px left the old integer offsets unchanged. The cached lettering stayed behind, and after a fresh paint it failed to return with the buttons. The test compares the canvas at the new position against an independent repaint forced by an appearance round trip. It compares the return with the original canvas. All 24 updated runs matched both times. Moving the entire bar horizontally still reused its original texture across all 40 draws.

The [240 release comparisons](../release/README.md) reproduced the exact earlier JSON lines. The [scaled input checks](../README.md#scaled-tabs-and-pickers) passed all 96 sequences. These measurements leave physical touch, composited display timing and native comparisons at fractional displacements open.

## Reproduce

Run with the site dependencies and Playwright browsers installed. The baseline is `2638a0521` (`glassloom-8ea27363203d77e8`). The revised source is `03890d590` (`glassloom-b0ac17d2c4b7c706`). The optional module argument accepts the versioned directory inside each built package.

```sh
node site/scripts/test-dock-measure.mjs "$previous"/glassloom-* --baseline
node site/scripts/test-dock-measure.mjs "$current"/glassloom-*
node site/scripts/test-dock-release.mjs "$current"/glassloom-* | diff -u evidence/verification/dock-feedback/release/current.jsonl -
node site/scripts/test-dock-feedback.mjs "$current"/glassloom-*
node site/scripts/test-dock-scale.mjs "$current"/glassloom-*
```
