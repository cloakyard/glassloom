# Two rejected Metal startup comparisons

**Both attempts failed warmup delivery at 120 Hz.** With a 450 ms timer starting the animation, the candidate never submitted position 1 in [attempt 1, independent controls](after/forward-1920-independent-120.json) or [attempt 2, opaque controls](../alternating-2/after/reverse-1920-opaque-120.json). Both windows first encoded position 2, about 500 ms after opening, before the 900–950 ms policy change could run. No drawable had an unknown callback or a zero presentation timestamp. The records cannot establish why the initial update was lost.

Across 48 windows, 1,150 of 1,152 warmups and all 5,760 measured positions appeared. Every measured position exceeded one requested interval. No submissions occurred during the final idle second. Each attempt alternated builds and reversed launch order on the same Apple M2 Max, macOS 27.3.1 (26C91), built-in 120 Hz display at 2×, light appearance. GPUI animated the scene without pointer or wheel input.

## The 60 Hz subset

All 24 windows in this subset delivered every position. Each row covers six windows. GPU totals include warmup and sum the rounded per-window readings. The final column is the median of the six window p95 update-to-display times.

| Attempt | Build | Extra draws | Extra GPU ms | Total GPU ms | Median p95 ms |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | Before | 31 | 20.644 | 544.697 | 28.376 |
| 1 | After | 14 | 8.892 | 518.579 | 27.842 |
| 2 | Before | 30 | 14.178 | 539.262 | 28.332 |
| 2 | After | 15 | 7.601 | 531.543 | 27.605 |

The candidate reduced repeats from 61 to 29 at 60 Hz. These two attempts remain excluded from release verification. From the repository root, the following command checks both probe identities, manifests, draw workloads, scheduler decisions and position histories. It requires the standard grader to reject exactly the two windows above.

```sh
python3 scripts/check_startup_attempts.py
```
