# Resolving one control on a page with many names

The Web [inspector](../../../../site/scripts/inspect/tree.mjs) now asks the browser for possible matches to the requested handle. This saves a pass through unrelated names in JavaScript when an agent focuses a field, fills it or starts a touch. Each lookup still checks for duplicate matches, including built-in IDs and Search aliases. Anonymous handles, point probes and full trees still need wider queries.

## Results

On a 4,004-node page with 1,001 explicit names, median handle lookup fell **10.3–37.7%** across six paired comparisons. WebKit p95 rose on both dense runs. These are browser automation round trips in microseconds, including handle disposal. They exclude gesture execution, boot, rendering and display latency.

| Engine | First median | Repeat median | First p95 | Repeat p95 |
| --- | ---: | ---: | ---: | ---: |
| Chromium 161 | 1,157.5 → 818.5 | 1,149.5 → 761 | 1,577 → 1,225 | 1,553 → 1,138 |
| WebKit 27.2 | 1,559 → 1,295.5 | 2,037.5 → 1,827 | 2,608 → 3,097 | 8,956 → 10,330 |
| Firefox 162 | 2,824 → 1,906.5 | 2,225 → 1,387 | 6,177 → 4,113 | 4,249 → 3,159 |

The [first dense run](dense-1.json) and [repeat](dense-2.json) name every row button. The [first sparse run](sparse-1.json) and [repeat](sparse-2.json) give only the target a name. On the sparse page Firefox handle p95 fell in both runs, from 6,966 to 5,351 µs and from 1,699 to 1,673 µs. Sparse WebKit median rose 4.6% in the first run and fell 10.5% in the repeat. Sparse Chromium p95 rose in the repeat. Concurrent validation and 30 samples per side limit conclusions about tail latency. We repeated the measurement after the builds finished.

## Repeating on a quieter Mac

With the VMs and other browser suites closed, WebKit's handle median improved on all three 30-pair runs. Its p95 rose from 1,462 to 1,993 µs in the [first](quiet-1.json) and from 1,794 to 2,185 µs in the [second](quiet-2.json). It fell from 2,176 to 1,262 µs in the [third](quiet-3.json). A 30-pair p95 is the second slowest observation.

We then ran [300 pairs](dense-300.json) per operation on the same page with both simulators shut down. Each row below measures resolving and disposing one handle, in microseconds.

| Engine | Earlier median | Revised median | Earlier p95 | Revised p95 |
| --- | ---: | ---: | ---: | ---: |
| Chromium 161 | 891 | 570 | 1,114 | 758 |
| WebKit 27.2 | 1,079 | 828 | 1,297 | 1,040 |
| Firefox 162 | 1,864 | 1,047 | 2,199 | 1,233 |

The longer run supports the improvement in typical handle lookup. Short-run WebKit tail latency remains variable. Hit testing has a different path. For example, Firefox p95 for a named hit report rose from 2,296 to 2,472 µs during the same run.

## Repeat

Measured December 30, 2026 on macOS 27.3.1 (26C91), Apple M2 Max, Node 26.15.1. The [benchmark](../../../../site/scripts/measure-target-lookup.mjs) opens a 390 × 844 CSS pixel page at 2× in each headless browser. It checks both versions resolve the same button above 1,000 rows, then runs six warmup pairs and 30 timed pairs in alternating order. The other two operations in each file compare hit reports for the named button and anonymous child. No input is sent.

From the repository root with the site dependencies and browsers installed, run each comparison twice.

```sh
mkdir -p target/target-lookup
git show 6fdaf62dd:site/scripts/inspect/tree.mjs > target/target-lookup/before.mjs
git show 6fdaf62dd:site/scripts/inspect/motion.mjs > target/target-lookup/motion.mjs
node site/scripts/measure-target-lookup.mjs target/target-lookup/before.mjs --dense
node site/scripts/measure-target-lookup.mjs target/target-lookup/before.mjs --dense --pairs=300
node site/scripts/measure-target-lookup.mjs target/target-lookup/before.mjs
node --test --test-concurrency=1 site/scripts/test-inspect-tree.mjs site/scripts/test-inspect-drive.mjs
```

The [regression test](../../../../site/scripts/test-inspect-tree.mjs) tracks reads on a 256-row page. Resolving the last row reads one row name. A duplicate on the body makes the next lookup fail. Conflicts with a Search alias or built-in ID also fail.
