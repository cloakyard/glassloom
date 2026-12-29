# Two glass rows with the same number of lenses

Two toolbars can each contain eight glass buttons. The [previous planner](../lead/README.md) assigned both toolbars to the same cache slot, discarding the other toolbar's plan on every visit. The [Metal planner](../../../../../../../patches/glass_region.rs) now considers the other slot when the first lens lies entirely outside its previous bounds. An empty slot or a slot for the same number of lenses is eligible. A different size keeps its slot. The check selects a candidate. The viewport, lens inputs and dependencies still determine reuse.

The cache retains at most two sets of geometry and transfer plans. The second allocation can now occur when a single size appears in two positions. The cache object remains 56 bytes on this arm64 build. The renderer still samples the live backdrop. Rows with overlapping first lenses can still compete for a slot. The Windows D3D11 path calls the uncached planner.

## CPU planning time

The [paired benchmark](../batches.rs) compared `82e03a0e0` with `8cdda7a10` on an Apple M2 Max, macOS 27.3.1, Rust 1.101.0, December 29, 2026. Each synthetic batch pair alternates for 3,072 visits per round. The table gives median paired reductions over 12 rounds after two warmups. Negative values indicate extra time. The first lens or a middle lens moves ¼ px per frame in the isolated tests. Whole groups move 1 px per frame. Resize alternates 1920 × 1080 and 1918 × 1078.

| Lenses per batch | Motion | [First](first/rows.csv) | [Repeat](repeat/rows.csv) | [Third](third/rows.csv) |
| ---: | --- | ---: | ---: | ---: |
| 2 | Still | 78.2% | 80.6% | 80.8% |
| 2 | First lens | 43.6% | 44.0% | 43.9% |
| 2 | All | −18.7% | −16.9% | −16.8% |
| 2 | Resize | −9.1% | −8.0% | −7.8% |
| 3 | All | −19.2% | −10.4% | −10.4% |
| 6 | Middle lens | 70.2% | 67.1% | 70.3% |
| 6 | All | −2.6% | −4.0% | −2.8% |
| 12 | First lens | 76.3% | 77.4% | 77.3% |
| 24 | Still | 91.8% | 90.8% | 90.9% |
| 24 | Middle lens | 82.9% | 82.9% | 82.9% |
| 24 | All | 3.2% | 3.2% | 3.9% |
| 32 | First lens | 83.8% | 83.1% | 83.6% |

The original [eight-lens pair](first/groups.csv) saved 87.3–87.5% at rest, 71.9–72.5% with the first lens moving and 73.9–74.1% with the middle lens moving across the [repeat](repeat/groups.csv) and [third](third/groups.csv) captures. Every paired round favored the new planner in those three scenarios. Moving all eight changed costs by less than 1% either way.

Small groups that move together still spend extra time switching slots. In the third capture, two moving lenses took 95.5 → 111.6 ns per batch and three took 129.8 → 142.9 ns. The broader motion benchmark overlapped other validation work in the [first](first/motion.csv), [second](repeat/motion.csv) and [third](third/motion.csv) runs. The first two captures also overlapped the Metal replay. Mixed profiles of 24 lenses ranged from 24.3% slower to 12.8% faster. Treat those results as inconclusive. These measurements exclude GPU work, frame delivery and physical input.

## Verification

All 28 Rust tests passed in debug and optimized modes. The new case checks touching rows, first-lens movement, a changing tail, a viewport switch and eviction. Each capture compared **500,064 batch visits** with fresh planning in both revisions. This includes 67,584 [mixed visits](../../prefix/check.rs), 405,504 [isolated changes](../../coverage/check.rs), 14,976 [motion visits](../../bench.rs), the original 6,240 alternating visits and 5,760 additional visits at six equal sizes. Masks, draw order, mip counts and both rectangles had to match.

The [Metal replay](metal.json) matched all 1,584 ordered draws and the [saved reports](../../offscreen/) after excluding batch GPU timings. The [replay bridge](../../../../../../../reference/interaction/MetalRegion.rs) retains the plan cache between images. The Rust tests independently exercise cache selection. The replay used the working tree before commit and the previous build's verified, unchanged Metal shader and bindings. The report records the revised planner digest.

## Repeat

Run from the project root with the prior revision available locally. Use a new directory for each capture.

```sh
study=evidence/performance/metal/plan/dependencies/groups
python3 "$study/lead/measure.py" --rows "$study/rows/first"
tmp=$(mktemp -d)
python3 "$study/lead/measure.py" --rows --capture --baseline 82e03a0e0083c93c7446cdd2362a2cbb438b200b "$tmp/new"
rustc --edition=2024 --test patches/glass_region.rs -o "$tmp/tests"
"$tmp/tests"
# On macOS with Metal and Xcode
./scripts/replay-metal "$tmp/offscreen"
python3 "$study/lead/replay.py" "$tmp/offscreen"
```
