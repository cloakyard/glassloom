# Adaptive labels between consecutive draws

**The label now stays protected until the next queued draw.** When a completed foreground read removes or inverts an opaque local backing just before the next photo frame, the new preview can undo that change. The [foreground sampler](../../../../../ports/web/foreground.mjs) keeps the exact result for the already scheduled draw. An unchanged label on unchanged glass takes that result without another transfer. A new preview or a cache hit replaces it. The last read when motion stops still applies immediately.

This behavior requires an adaptive plate, an opted-in `gl-legible` label and a provisional opaque backing. Unprotected lettering still gets a needed correction immediately. In a continuously repainted, unkeyed video the backing can stay visible while successive previews need protection. If the app keeps submitting a paused video as new artwork, give the unchanged frame a stable key or stop invalidating the surface. The sampler does not add a timer, draw request or transfer.

## Observed changes

On December 29, 2026 the [headless browser fixture](../../../../../site/scripts/test-luminance-photos.mjs) ran on macOS 27.3.1 (26C91), Apple M2 Max, Chromium 161.0.8219.4 with SwiftShader. It used WebGPU and WebGL 2, each at 2×. Light used a new backdrop key per frame. Dark used unkeyed repaints. The script moved the same [four photos](../README.md) under three 160 × 48 CSS px buttons with Clear, Regular and Frosted glass. Each sweep crossed crops 0 through 5 and returned through 4 to 1. Three passes gave 120 draws per backend and theme. No clicks, touch or software delays were injected.

The fixture recorded each label's DOM ink and backing at draw submission, then again as the next paint began. One pass through both backends and themes includes 1,428 label intervals (119 × 3 × 4). **Backing gaps** count an absent backing between two protected submissions. **Reversals** count an intermediate change that returned to exactly the same ink and backing. The categories can overlap. **Changes** count both state transitions within each interval, including changes intended by the new artwork.

| Run | Backing gaps | Reversals | Changes | Completed reads |
| --- | ---: | ---: | ---: | ---: |
| [First, before](first-before.json) | 357 | 269 | 1,155 | 348 |
| [First, after](first-after.json) | 0 | 0 | 504 | 216 |
| [Repeat, after](repeat-after.json) | 0 | 0 | 504 | 221 |
| [Repeat, before](repeat-before.json) | 71 | 50 | 633 | 256 |

Completion timing varied with browser load. A pending transfer can span multiple draws. These counts do not establish an improvement in GPU time, frame rate or display latency. [Controlled tests](../../../../../site/scripts/test-foreground-history.mjs) also complete a read on every draw, exercise host edits and opt-out, and check the first unchanged draw and final idle read.

All 1,440 submitted label choices per run matched the [pixel-graded previews](../results.json), including the reverse path. Every last read matched the graded resting result and remained stable during five more animation callbacks. Two separate delayed-read captures of the revised build each matched 1,176 of 1,176 archived label crops pixel for pixel, including the masks. This preserves the measured 4.5∶1 minimum requirement across 184,896 fully covered icon and text pixels. In each pass two of the 392 full screenshots differed by one channel level outside the crops, including one settled image without ink. The strict historical full-frame comparison therefore did not pass. The crop test excludes the surroundings.

The [integrated run](integrated.json) also included the menu and dock changes at `3e675e95d` in `glassloom-3e1c07acfba1c294`. Its 318 completed reads gave zero backing gaps, zero reversals and 504 changes. The delayed capture matched all 1,176 label crops, all 192 settled screenshots and the original contrast report. Four preview images with ink hidden differed by one channel level outside the crops.

A [second integrated run](sibling.json) included the adjacent menu fix at `f9799ef70` in `glassloom-8ea27363203d77e8`. The first attempt exceeded the 12-second fixture deadline at WebGPU pose 57 while the simulator and standalone browser tests ran concurrently. After the concurrent GPU workload subsided, all four 120-draw sweeps completed with the same deadline. There were 313 reads, 504 changes, zero gaps and zero reversals over 1,428 intervals. All 1,176 label crops matched again. Timing under contention remains open.

The live replay observed JavaScript state during rendering. It cannot count displayed flashes or grade contrast between display refreshes. The [SwiftUI comparison](../../../../interaction/luminance/apple/README.md) covers stationary controls. SwiftUI timing, physical devices, continuous video playback and human perception remain unverified.

## Replay

From the repository root with the site dependencies, Playwright Chromium and the Python grading environment installed, recheck the archive and lifecycle tests.

```sh
node site/scripts/test-foreground-motion.mjs
node --test site/scripts/test-foreground-history.mjs site/scripts/test-luminance-preview.mjs
python3 scripts/verify-luminance-photos.py --check-recorded
```

The saved motion reports use `b` and `w` for black and white ink, with uppercase for an opaque backing. To isolate the change, overlay only the two runtime modules on the prior source. This recreates `glassloom-066328ab721bf001` and `glassloom-ba14313eee37089b`. Capture timing and transfer counts can vary.

```sh
work=$(mktemp -d)
mkdir "$work/source"
git archive 728c1cd46 LICENSE ports/web shaders/glass.wgsl crates/glassloom/src/calibration.rs |
  tar xf - -C "$work/source"
node "$work/source/ports/web/build.mjs" "$work/before"
git archive 0f122b50d ports/web/foreground.mjs ports/web/surface.mjs |
  tar xf - -C "$work/source"
node "$work/source/ports/web/build.mjs" "$work/after"
for pass in first-before first-after repeat-after repeat-before; do
  GLASSLOOM_WEB_PACKAGE="$work/${pass#*-}" node site/scripts/test-luminance-photos.mjs "$work/$pass" --motion
done
node site/scripts/test-foreground-motion.mjs --live "$work/first-after"
node site/scripts/test-foreground-motion.mjs --live "$work/repeat-after"
GLASSLOOM_WEB_PACKAGE="$work/after" node site/scripts/test-luminance-photos.mjs "$work/pixels"
node site/scripts/test-foreground-motion.mjs --pixels "$work/pixels"
```

For the combined build, repeat the capture with the complete Web source from `3e675e95d` instead of overlaying two files on `728c1cd46`.
