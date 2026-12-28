# Switch rail during a drag and rapid changes

The [Web switch](../../../../ports/web/switch.mjs) skips a settled color spring until the target changes. It compares the next slide, tint and flags with the last values sent to the rail. The comparison must use the last paint because the thumb can cross the middle twice between frames. A zero slide override stays distinct from an absent override, which follows the native checkbox.

## Interaction replay

The [paired test](../../../../site/scripts/test-thumb-lift.mjs) ran on an Apple M2 Max with macOS 27.3.1 (26C91) on December 29, 2026. It compared the extracted `glassloom-e4cfb250c942756c` module from `05329b308` and `glassloom-1c1ea30e67495b60`. Chromium 161.0.8219.4, WebKit 27.2 and Firefox 162.0.1 each ran eight trials at 390 × 844 CSS px and 2× scale. Trials cover synthetic touch in both directions with standard and reduced motion, ending in release or cancellation.

The [24 switch trials](paired.jsonl) matched all **9,000 samples**. Each trial includes 255 virtual clock samples of a 650 ms hold, a drag to the far end and back, a second crossing, and release or cancellation. Another 120 samples cover four rapid DOM activations and two binding changes before the next draw. The comparison includes the thumb bounds, lift, rail color, flags, inline CSS, checkbox state, changes, optical invalidations and requests for another frame. The test also checks the final binding independently and counts repeated operations even when the browser ignores them.

| Calls after mount | Previous | Revised |
| --- | ---: | ---: |
| Set or remove slide and tint properties | 6,864 | 4,980 |
| Toggle rail state flags | 6,864 | 228 |
| Total rail operations | 13,728 | 5,208 |
| Repeated rail operations within that total | 8,520 | 0 |
| Exponential evaluations across the switch | 5,964 | 5,580 |

The 62.1% reduction is in rail calls. It includes idempotent setters that might have caused no style or layout work. The test counts calls to `Math.exp` separately. The unchanged [recorded input replay](../../../../site/scripts/replay-control-input.mjs) also passed 24 switch trials per browser at 60 and 120 Hz using [SwiftUI iPhone and iPad simulator contacts](../../../interaction/apple-27/sliders/README.md) from 27.3. Batched and separate input agreed to 0 px and 0 tint percentage points. All 24 final selections per browser matched the native binding.

## Timing a batch of host changes

The [timing harness](measure.mjs) mounts 32 switches, then changes their native checked values and calls `refresh()` six times at ten-tick intervals in a 200-tick window. Each batch repeats this window 18 times at a virtual 120 Hz. Each build runs the same 54,144 controller callbacks. The timer measures elapsed time for the synchronous loop, including binding updates and DOM calls. Mount, initial layout and teardown happen outside it. The harness neither requests a glass canvas nor waits for layout, paint or physical presentation on each tick.

Each run discards four warmup pairs and alternates which build goes first for 16 timed pairs. Each row in the captures is one browser with entries of previous milliseconds, revised milliseconds and common callback count. The table shows median batch times and the median of the per-pair savings.

| Browser | [First run](first.jsonl), ms | [Second run](second.jsonl), ms | Paired savings, first and second |
| --- | ---: | ---: | ---: |
| Chromium | 56.2 → 53.0 | 57.0 → 53.6 | 6.8%, 6.5% |
| WebKit | 73.0 → 70.5 | 76.0 → 74.5 | 2.8%, 2.6% |
| Firefox | 104.5 → 97.5 | 107.0 → 100.0 | 7.1%, 6.1% |

Physical touch and trackpad switching, screen presentation and GPU timing remain unverified by these runs.

## Reproduce

Build both versions in separate checkouts with `node ports/web/build.mjs "$output"`. Set `previous` and `current` to the two output directories. Run from the revised checkout with the site dependencies and Playwright browsers installed.

```sh
node site/scripts/test-thumb-lift.mjs "$current"/glassloom-* "$previous"/glassloom-* | grep '"slider":false'
node evidence/verification/thumb-lift/rail/measure.mjs "$previous"/glassloom-* "$current"/glassloom-*
for engine in chromium webkit firefox
do
  node site/scripts/replay-control-input.mjs evidence/interaction/apple-27/sliders "$engine" --delivered-landings
done
```
