# Time to analyze a recorded gesture

The [motion inspector](../../../../site/scripts/inspect/motion.mjs) now projects each target into its reference box once per sample. It keeps a signed delta only when a step sets a new maximum or first crosses the requested threshold. This changes how quickly an agent can read an existing recording. The browser still samples the same frames.

## Results

All 143 reports matched the previous implementation exactly in each run. The table shows median microseconds per report. The inspector was faster in all 16 paired batches for each case in each run.

| Input | [First run](first.csv) before → after | [Repeat](repeat.csv) before → after |
| --- | ---: | ---: |
| Single moving row relative to its container, with direction | 8.835 → 4.442 | 10.805 → 4.815 |
| 16 targets in the viewport | 1,242.953 → 414.808 | 1,912.289 → 635.499 |
| 15 targets relative to a moving container | 1,332.633 → 500.031 | 1,870.990 → 693.665 |
| Same 15 targets with direction | 1,498.343 → 674.581 | 2,287.777 → 1,004.783 |

The [benchmark](measure.mjs) checks the following inputs before timing.

- 120 touch strokes from [Inbox](../samples.jsonl), the [startup comparison](../startup/samples.jsonl) and the [swipe tracking comparison](../../swipe-motion/contact/inbox.jsonl). Each retains the observed Chromium callback times and horizontal position. The benchmark reconstructs fixed sizes and a stationary reference box. The historical traces used emulated touch.
- Three synthetic traces at the 16-target limit with 600 callbacks and two explicit endpoint reads. The targets move at different phases while sharing the same size changes. The relative cases use a moving and resizing reference.
- Twenty extra correctness checks combine missing targets, collapsed boxes, uneven intervals, a delayed final read, the four directions or no direction, and truncated or complete traces. These are excluded from the timings.

The two processes ran on Apple M2 Max, macOS 27.3.1, Node.js 26.15.1 on December 29, 2026. Background work was uncontrolled. Each case compares `d6d1d7822` and `1cd673f8c` within the same process. Four warmup pairs precede 16 measured pairs, alternating which implementation runs first. Divide each batch’s nanoseconds by its report count and then take the median across pairs for each version. Timings cover host-side motion analysis only. Loading recordings, collecting layout in the browser, transport, rendering and display delivery are outside the measurement.

## Reproduce

Use a checkout with the original commit available in local Git history. From the repository root run

```sh
node evidence/verification/inspection-motion/scan/measure.mjs > target/scan.csv
node site/scripts/test-inspect-tree.mjs
node site/scripts/test-inspect-drive.mjs
node site/scripts/test-inspect-inbox.mjs
```

The initial drive suite reported `stale` with `reload-required` when a Web source changed during Aperture startup. Replaying from an isolated copy of `1cd673f8c` passed all 19 tree and 12 drive tests, including Aperture. Both WebGL 2 and solid Inbox passed the drag and cancellation sequences.
