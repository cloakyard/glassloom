# Keeping edits intact while scrolling a table

Scrolling a single row could replace a draft with the stored value. In a [packaged editor test](../../../site/scripts/test-table-consumer.mjs), Chromium, Firefox and WebKit all replaced “in progress” with “Row 2” and moved the caret to the end. All three now keep the draft, selected text and focus, without a DOM mutation inside that row. A host update with the same row objects still applies the edited label. Once the row leaves the viewport, focus returns to the grid and the active descendant clears. Scrolling back restores the selection and displays the latest stored value.

The [virtual collection](../../../ports/web/collections.mjs) leaves retained cell positions alone when only the visible range changes. The [table](../../../ports/web/table.mjs) tracks the last data and column update seen by each mounted row. An editor entering the viewport receives its initial patch. Retained editors keep their local state across scroll steps. Sorting, disclosure, column changes and explicit data updates still refresh mounted content. The [integration guide](../../../ports/web/README.md#edit-a-table) explains when to keep drafts in the host.

## Measurements

The [first run](table.json) and [repeat](table-repeat.json) each compare `glassloom-a6c716dcf1821d03` with `glassloom-99af0dc47b7c9fd8`. In every browser and both runs, 48 single-row scrolls produced **144 table body mutations**, down from **7,440**. The custom editor patch ran 48 times instead of 960. Each step removed one row, inserted one and set selection on the new row. The 19 retained rows needed no edits.

Each time below is the median in milliseconds for a full 48-step sequence. Measurements include event handling and a synchronous layout read after each step. They exclude mounting, observation and teardown.

| Browser | First run | Repeat |
| --- | ---: | ---: |
| Chromium 161 | 9.90 → 4.00 | 9.85 → 4.20 |
| Firefox 162 | 23.0 → 13.0 | 26.5 → 17.5 |
| WebKit 27.2 | 27.0 → 18.0 | 25.0 → 17.0 |

Headless Playwright on macOS 27.3.1 (26C91), Apple M2 Max, Node 26.15.1. The [test](../../../site/scripts/test-selection-consumer.mjs) sets the scroll offset and dispatches a synthetic scroll event in a 10,000-row table with four columns and 20 visible rows. It advances 24 rows and reverses 24. A separate observed pass checks the mounted IDs, text, selection, focus, active descendant and accessible metadata across the two builds. The repeat also compares row heights and offsets. After a warmup, eight timed pairs alternate execution order. Other development work shared the Mac. Paint, presentation latency, native wheel and touch input, screen reader output and SwiftUI performance remain unmeasured here.

## Reproduce

Use a checkout with the baseline commit, site dependencies and Playwright browsers. Run from the repository root.

```sh
mkdir -p target
out=$(mktemp -d target/web-table.XXXXXX)
mkdir "$out/source"
git archive 3ecdaba48e950d190ae2d3bb87acd2d421fd17d1 -- LICENSE ports/web shaders/glass.wgsl crates/glassloom/src/calibration.rs | tar -x -C "$out/source"
node "$out/source/ports/web/build.mjs" "$out/before"
node ports/web/build.mjs "$out/after"
node site/scripts/test-selection-consumer.mjs "$out/before" "$out/after" --table
```
