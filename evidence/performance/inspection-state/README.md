# Verifying an action from a coding agent

**A tap on the route card reached its target and left the save button unchanged.** In the [Dispatch replay](dispatch.jsonl), the new [state check](../../../docs/agent-protocol.md#check-the-result-of-an-action) caught the missed save. The [replies](dispatch-out.jsonl) show `pressed:false` at step 1, a mismatch on step 2 and a successful tap on the actual button at step 3. The session continued after the failure and exited 1. The replay used Chromium’s emulated touch at 390 × 520 CSS px, 2×, Light and software WebGL 2.

A state check measures just the requested controls and their ancestor paths in a single browser task. Full tree and hit diagnostics remain available. A successful traced action now waits until the end of the trace for its state read, eliminating a discarded tree walk. The tests cover missing and duplicate names, a replacement button, stacked layout contexts, keyboard focus, checked state, clipped geometry, a transparent blocker and a live touch during a check.

## Warm sessions

On December 29, 2026 we used an Apple M2 Max with macOS 27.3.1 (26C91), Node 26.15.1 and headless browsers. Each comparison used six warmup pairs and 30 measured pairs with alternating order. Other development and validation work ran concurrently.

The [public drive test](aperture.py) checked the first tab and circular lens in a stationary Aperture view. On [Chromium with software WebGL 2](aperture.json), at 390 × 844 CSS px and 2×, median request time was **8 ms** for `check` and 10 ms for `tree`. The p95 was 9 and 12 ms respectively. Median JSON replies measured 3,676 and 69,552 bytes. Every observed node matched its full-tree counterpart. Times use the CLI’s integer `elapsedMs`, including source and renderer checks. They exclude browser launch and writing the JSON line.

## Browser queries

The [Playwright benchmark](../../../site/scripts/measure-inspect-state.mjs) read the first and last controls on a synthetic document with one named button per article. The final button was outside the viewport. It compared all five returned nodes, including ancestors, against the full tree on every iteration. No input or screenshots were involved. Times include the Playwright round trip and decoding. The table gives the [repeat](state-repeat.json) in microseconds. The [first measurement](state-first.json) showed lower median query times for the selected controls in all six cases as well.

| Browser | DOM nodes | Full median | Selected median | Full p95 | Selected p95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Chromium 161 | 148 | 1,898 | 636 | 2,187 | 763 |
| WebKit 27.2 | 148 | 3,215 | 1,170 | 3,546 | 2,106 |
| Firefox 162 | 148 | 3,754 | 1,757.5 | 6,568 | 2,478 |
| Chromium 161 | 4,004 | 38,951.5 | 1,435 | 40,497 | 1,816 |
| WebKit 27.2 | 4,004 | 49,929.5 | 2,037 | 51,202 | 2,763 |
| Firefox 162 | 4,004 | 43,202.5 | 3,258.5 | 47,599 | 6,121 |

The 4,004-node results occupied 2,362–2,393 JSON bytes for five nodes and 1,843,058–1,899,251 bytes for the full hierarchy. Time still depends on the number of named controls, DOM order and path depth. Use full snapshots to audit unrelated components and glass composition.

## Source validation

The [source reader](../../../site/scripts/inspect/package.mjs) reads independent directories concurrently and computes one fingerprint after combining app and package bytes. Each call still reads every input. The [paired benchmark](../../../site/scripts/measure-inspect-sources.mjs) compared every byte and source ID with the previous reader at `e97d80570`. Dispatch’s [first median](source-first.json) fell from 2,570 to 1,656 µs. Inbox fell from 2,541 to 1,654.5 µs. In the [repeat](source-repeat.json), both app medians also fell. Aperture’s repeat median rose from 3,969 to 4,161 µs and the base p95 rose from 4,760 to 5,911 µs. Each report identifies the inputs used for that run. The Web sources changed between runs.

In a separate concurrent run an Inbox session detected a source edit, and a changing layout invalidated an Aperture capture. Both suites passed on rerun. The Aperture test now requires two equal layouts across animation callbacks before requesting the PNG and still checks for changes during capture. The guard regression replaces files without changing their sizes or timestamps. These tests cover inspection behavior. Physical input, glass fidelity, GPU throughput and display latency require separate measurements.

## Repeat

From the project root with the site’s Playwright browsers installed, run the following commands. The final replay deliberately exits 1 after the missed save.

```sh
node site/scripts/test-inspect-tree.mjs
node site/scripts/test-inspect-drive.mjs
node site/scripts/test-inspect-inbox.mjs
node site/scripts/test-inspection.mjs
node site/scripts/measure-inspect-state.mjs
python3 evidence/performance/inspection-state/aperture.py
mkdir -p target/inspect
git show e97d80570:site/scripts/inspect/package.mjs > target/inspect/previous-sources.mjs
node site/scripts/measure-inspect-sources.mjs target/inspect/previous-sources.mjs
node site/scripts/inspect.mjs drive app/dispatch --renderer webgl --capture never < evidence/performance/inspection-state/dispatch.jsonl
```
