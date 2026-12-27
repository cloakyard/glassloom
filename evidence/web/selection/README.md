# Web selection and filtering

The packaged [folder tree](../../../ports/web/collections.mjs) used to rebuild the hierarchy and patch every row for each selection. A selection now updates the old and new cursor, including a visible ancestor of a hidden selection. The tree still evaluates host branch labels, publishes a fresh list of visible IDs and fully reconciles disclosure, host data updates and filtering. [Library](../../../ports/web/library.mjs) checks live labels and membership together in one pass, writing visibility and selection only when a value changes.

See the [virtual table comparison](table.md) for scrolling and editing in a 10,000-row data set.

## Measurements

[Raw samples](samples.json) pair `glassloom-136b32f18786b18f` with `glassloom-a6c716dcf1821d03`. Each timing is the median in milliseconds for a complete sequence. Each write count covers the list's descendants in a separate pass and was identical across engines.

| Sequence | DOM mutations | Chromium 161 | Firefox 162 | WebKit 27.2 |
|---|---:|---:|---:|---:|
| 20 tree selections | 72,020 → 80 | 21.75 → 1.05 | 22 → 3.5 | 39.5 → 20 |
| 20 Library selections | 10,240 → 40 | 3.8 → 2.95 | 4 → 3 | 9 → 7 |
| 8 Library filter changes | 6,396 → 1,010 | 3.1 → 2.05 | 6 → 6 | 8.5 → 8 |

Tree selection showed the clearest gain in every engine. Filtering still hides and reveals large groups of rows. The Firefox median for that sequence was unchanged. Some browser clocks recorded only whole milliseconds, so small differences can fall within the timer resolution.

The regular consumer suite checks [tree focus, hidden selections and changing branch labels](../../../site/scripts/test-collection-consumer.mjs) and [Library reselection and live option renaming](../../../site/scripts/test-library-consumer.mjs). Both guards rejected the old redundant writes in Chromium. The updated controls passed the focused checks in all three engines.

## Reproduce

Use a checkout containing the baseline commit. From the repository root, install the site dependencies and Playwright browsers if needed, then build both packages into fresh directories.

```sh
npm --prefix site ci
(cd site && npx playwright install chromium firefox webkit)
mkdir -p target
out=$(mktemp -d target/web-selection.XXXXXX)
mkdir "$out/source"
git archive 47fd59363ada7969ad0d6d59cffbba4cc9ca326b -- LICENSE ports/web shaders/glass.wgsl crates/glassloom/src/calibration.rs | tar -x -C "$out/source"
node "$out/source/ports/web/build.mjs" "$out/before"
node ports/web/build.mjs "$out/after"
node site/scripts/test-selection-consumer.mjs "$out/before" "$out/after"
```

The [comparison](../../../site/scripts/test-selection-consumer.mjs) uses both generated entry points and requires identical packaged CSS. Each browser loads 512 locations as a tree of 16 expanded folders with 31 children each or as a Library list. Twenty key events move down twelve times, jump to the end, move up six times, then return home. Eight input events narrow the list, broaden the search and clear it. The observed pass compares callbacks, scroll position, selection, tab stops, focus, hidden options, active descendant, title and count. An additional warmup precedes eight measured pairs with alternating order.

## Scope

Headless Playwright on macOS 27.3.1 (26C91), Apple M2 Max, Node 26.15.1. Synthetic key and input events run the packaged handlers against a live DOM at 820 × 720 CSS pixels. Timings include synchronous layout queries after each event. Mounting, imports, observer work and teardown are outside the timed samples. These runs do not measure paint, compositor latency, screen reader output, touch on devices or SwiftUI performance.
