# How sensitive is Metal latency to the measurement window?

**Keep the full 120 updates as the primary measure.** In the [display-start study](../README.md), the revised scheduler raised the median window p95 by 2.513 ms at 120 Hz. The final 60 updates alone show a 0.010 ms increase. Both comparisons have three faster and three slower matched windows. They do not establish a general latency improvement.

These are the same 24 archived windows on an Apple M2 Max running macOS 27.3.1 (26C91), built-in 120 Hz display at 2×, light appearance. GPUI animated a photograph without pointer or wheel input. Each rate and build includes three 24-control workloads in both launch orders. The 3840 × 2160 drawable exceeded the panel width.

## Which observations change the result?

Each window starts with 24 warmups. The full statistic uses positions 25–144. Positions 85–144 give every window an equally sized sample after startup, beginning at least 1.192 seconds after opening. The [analysis](latency.json) reports the median of six rounded window p95 values, the p95 of all positions pooled across windows and the median of the six matched differences. Each answers a different question. All times below are milliseconds.

| Rate | Positions | Window median before → after | Pooled before → after | Median paired change |
| --- | --- | ---: | ---: | ---: |
| 60 Hz | Full | 28.886 → 28.734 | 29.041 → 29.021 | +0.029 |
| 60 Hz | Last 60 | 28.341 → 28.261 | 28.662 → 28.560 | −0.058 |
| 120 Hz | Full | 39.069 → 41.582 | 47.625 → 47.215 | +2.527 |
| 120 Hz | Last 60 | 38.992 → 39.002 | 48.520 → 47.640 | +1.714 |

The 120 Hz builds both delivered 116.572 distinct positions per second across 714 intervals. The summed time beyond the requested update schedule was 120.769 ms before and 120.821 ms after. Both builds had 14 update gaps and 21 presentation gaps over 12.5 ms, with zero extra draws. At 60 Hz the number of extra submissions fell from 33 to 18, including warmup. Neither build repeated a position in the last 60. The count of gaps between distinct presentations over 25 ms fell from 13 to 8. A long interval exceeds 1.5 requested periods. This counts gaps in the recorded clocks, without inferring lost hardware refreshes or counting time between trials.

## Where to look next

The [analyzer](../../../../../scripts/analyze_startup_latency.py) selects the nearest-rank p95 using the earliest positive presentation for each distinct position. The five stage durations come from that drawable alone. At 120 Hz all six revised p95 frames occurred after the one-second startup boost.

| Revised 120 Hz frame | Drawable wait | Other time through encode | Encode to GPU | Execution | GPU end to display | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Independent, step 99](after/forward-1920-independent-120.json) | 8.783 | 0.868 | 0.562 | 0.485 | 38.322 | 49.018 |
| [Shared, step 66](after/forward-3840-shared-120.json) | 14.637 | 0.961 | 0.657 | 1.327 | 29.960 | 47.542 |

After the boost, 202 revised 120 Hz updates started less than 1 ms after the preceding position's last encode. Their median latency was 40.533 ms, including a median drawable wait of 7.362 ms. For the 176 updates starting at least 5 ms later those medians were 27.459 and 0.108 ms. The previous build showed a similar association. The groups mix workloads and display phases. They cannot establish that delaying the next update would help.

Capture display wake time, dispatch time and the intended presentation target together with these clocks to test whether callbacks reach the application in a burst. Keep the original update count, order, idle and latency checks. The archived traces cannot measure the delay before the update handler.

## Verify from the repository root

Both manifests, the original scores, matching workloads and scheduling policies must pass before any comparison. Use `--write` only to regenerate the analysis from graded traces.

```sh
python3 scripts/analyze_startup_latency.py --check-recorded
python3 -m unittest discover -s scripts -p test_analyze_startup_latency.py
```
