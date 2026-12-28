# Looking up a Web control from a coding agent

On a 4,004-node page, median round-trip time for a handle or point probe fell **43–55%** in the [repeat](repeat.json). Each request used the same running browser and returned the same live control or hit result. The [inspector](../../../site/scripts/inspect/tree.mjs) now considers only elements that can supply an alias when resolving a name. For anonymous IDs it reads DOM order on demand. No index survives a page edit. Full tree and verification calls still describe every element.

## Warm measurements

| Browser | Operation | Median µs, before → after | p95 µs, before → after |
| --- | --- | ---: | ---: |
| Chromium 161 | Named handle | 2,074 → 1,003.5 | 2,245 → 1,151 |
| Chromium 161 | Named button probe | 1,930 → 924 | 2,083 → 1,008 |
| Chromium 161 | Anonymous child probe | 1,911 → 869 | 2,003 → 987 |
| WebKit 27.2 | Named handle | 2,566 → 1,183.5 | 3,241 → 2,134 |
| WebKit 27.2 | Named button probe | 2,599 → 1,265 | 2,771 → 1,471 |
| WebKit 27.2 | Anonymous child probe | 2,621 → 1,304 | 2,971 → 1,907 |
| Firefox 162 | Named handle | 3,669.5 → 1,814.5 | 4,104 → 2,049 |
| Firefox 162 | Named button probe | 3,840.5 → 2,176.5 | 6,443 → 2,470 |
| Firefox 162 | Anonymous child probe | 3,868 → 2,142 | 6,562 → 2,474 |

The [first run](first.json) overlapped a stalled test process. Its medians also fell in all nine cases, but WebKit handle p95 rose from 5,642 to 6,734 µs. The table uses the repeat after stopping that process. Each measurement used six warmup pairs and 30 measured pairs with alternating order, including the Playwright call and handle disposal or result comparison. The host was an M2 Max on macOS 27.3.1 (26C91) with Node 26.15.1.

The [benchmark](../../../site/scripts/measure-target-lookup.mjs) uses a synthetic 390 × 844 CSS pixel viewport at 2×. It probes the center of a button and its anonymous child above 1,000 articles with private IDs. Neither call sends input. The timings exclude launch, screenshots, full-tree requests, physical touch and display latency. Costs can vary with the number of aliases, DOM position and hit stack.

The [tree tests](../../../site/scripts/test-inspect-tree.mjs) compare target identity and complete hit results before and after removing an anonymous blocker, resolving duplicate aliases and inserting a new first child. All seven tree tests and six [drive tests](../../../site/scripts/test-inspect-drive.mjs) passed in Chromium, including synthetic taps and Aperture pointer reversal.

## Repeat locally

From the repository root, with the site dependencies and Playwright browsers installed, run the following commands.

```sh
set -eu
mkdir -p target/target-lookup
git show 1f2e547ce:site/scripts/inspect/tree.mjs > target/target-lookup/before.mjs
node site/scripts/test-inspect-tree.mjs
node site/scripts/test-inspect-drive.mjs
node site/scripts/measure-target-lookup.mjs target/target-lookup/before.mjs > target/target-lookup/results.json
```
