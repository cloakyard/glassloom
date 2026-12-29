# Rebuilding short moving glass rows

The [two-slot cache](../rows/README.md) saved most of the work when one lens moved, but switching slots cost extra time when two or three lenses moved together. The [planner](../../../../../../../patches/glass_region.rs) now uses six entries for the transfer rectangles and dependency masks when rebuilding rows of two through six lenses. Together those arrays hold 120 bytes instead of 640. Larger groups and fresh plans use 32 entries. Both sizes run the same scheduling rules, including overlap checks, strip merging, mip depth and radial trimming.

The cache stays at 56 bytes on this arm64 build. Specialization costs code space. An optimized Rust object exposing one call to `PlanCache::prepare` with a copied slice iterator grew from 15,464 to 18,216 bytes of machine code in its Mach-O text section. Linked app size and peak stack use were not measured. Windows uses the uncached planner.

## CPU planning time

The [benchmark](../batches.rs) alternated two synthetic rows on an Apple M2 Max with macOS 27.3.1 and Rust 1.101.0 on December 29, 2026. Each capture compared `ee30164ee` with `73b062dd7`. Each cell shows the median paired reduction in CPU time per batch over 12 rounds of 3,072 visits after two warmups. Moving all lenses shifts them by one pixel per frame. Isolated movement is ¼ pixel per frame. Resize alternates 1920 × 1080 and 1918 × 1078. Negative values indicate extra time.

| Lenses per row | Motion | [First](first/rows.csv) | [Repeat](repeat/rows.csv) | [Third](third/rows.csv) |
| ---: | --- | ---: | ---: | ---: |
| 2 | All | 19.6% | 19.3% | 18.8% |
| 2 | Resize | 25.2% | 24.2% | 23.3% |
| 2 | First lens | 8.4% | 8.8% | 8.0% |
| 3 | All | 11.7% | 13.4% | 12.4% |
| 3 | Resize | 10.8% | 11.5% | 10.0% |
| 6 | All | 7.1% | 6.1% | 6.5% |
| 6 | Resize | 6.0% | 4.7% | 5.0% |
| 12 | First lens | 1.9% | 1.7% | −12.6% |
| 24 | All | 0.0% | 1.1% | 1.2% |
| 32 | All | −0.4% | −0.5% | −1.6% |

All 36 rounds per size favored the compact path for whole-row motion at two, three and six lenses. In the repeat capture those batches took 98.6 → 79.6 ns, 123.2 → 108.5 ns and 220.6 → 207.5 ns. The [single-row](first/motion.csv) three-lens pixel test saved 8.8–9.2% across the [repeat](repeat/motion.csv) and [third](third/motion.csv) runs.

The computer also ran other validation work. Some larger workloads regressed or varied across runs. Moving three alternating batches of 3, 8 and 24 lenses took [18.1% longer](first/groups.csv) once, then [1.1%](repeat/groups.csv) and [1.0%](third/groups.csv) less time. The 32-lens row moving as a whole was slightly slower each time. These CPU timings exclude GPU execution, frame pacing and physical input.

## Did the previous regression go away?

Three additional captures compared the same code with `82e03a0e0`, before equal-size rows could alternate cache slots. The two- and three-lens regressions reversed in all three captures. Six moving lenses gave mixed results. Compare paired changes within a capture because host load varied.

| Lenses per row | Motion | [First](original/rows.csv) | [Repeat](original2/rows.csv) | [Third](original3/rows.csv) |
| ---: | --- | ---: | ---: | ---: |
| 2 | All | 5.8% | 5.6% | 5.9% |
| 2 | Resize | 18.5% | 18.3% | 15.0% |
| 3 | All | 2.4% | 2.7% | 2.6% |
| 6 | All | −8.3% | 3.6% | 10.4% |

The original eight-lens test retained [87.5–89.2% savings at rest](original/groups.csv), [73.0–73.3% with the first lens moving](original2/groups.csv) and [73.9–74.2% with the middle lens moving](original3/groups.csv) across these captures.

## Verification

All 29 planner tests passed in debug and optimized builds. The boundary test includes a final shallow lens overlapping the first draw. Every capture compared 500,064 visits with fresh plans and both Git revisions, including 67,584 [mixed groups](../../prefix/check.rs), 405,504 [isolated changes](../../coverage/check.rs), 14,976 [motion visits](../../bench.rs) and 12,000 [alternating visits](../batches.rs). Masks, draw order, both rectangles and mip depths matched.

The [Metal replay](metal.json) matched all 1,584 ordered draws and the six [saved reports](../../offscreen/) after excluding batch GPU timings. The [bridge](../../../../../../../reference/interaction/MetalRegion.rs) keeps its plan cache across images. The recorded revision is the working tree's parent. The planner digest identifies the tested source, installed by `scripts/prepare`. Replay reused the verified GPUI shader and bindings from the previous build.

A [focused replay](rows.py) rendered two alternating rows with 2, 3, 6 or 7 lenses at 1024 × 512 and 1022 × 510. It inverted the striped backdrop at fixed geometry, moved every lens by fractional and whole pixel offsets, then overlapped the last Clear lens with the first. Each of [80 frames](rows.json) matched every RGB pixel from an untrimmed snapshot per draw in input order using the same texture coordinates. A second run reproduced all hashes and pass counts.

## Repeat

Run from the repository root with both reference revisions available. The final commands require a Mac with Metal, Xcode and the GPUI build outputs.

```sh
study=evidence/performance/metal/plan/dependencies/groups
tmp=$(mktemp -d)
python3 "$study/lead/measure.py" --rows "$study/compact/first"
python3 "$study/lead/measure.py" --rows --capture --baseline ee30164eee386795b97b29a279afebb567f3ae62 "$tmp/prior"
python3 "$study/lead/measure.py" --rows --capture --baseline 82e03a0e0083c93c7446cdd2362a2cbb438b200b "$tmp/original"
rustc --edition=2024 -O --test patches/glass_region.rs -o "$tmp/tests"
"$tmp/tests"
./scripts/replay-metal "$tmp/offscreen"
python3 "$study/lead/replay.py" "$tmp/offscreen"
bindings=$(cargo build --locked -p glassloom-probe --features presentation-trace --message-format=json | python3 -c '
import json, pathlib, sys
dirs = {pathlib.Path(m["out_dir"]) for m in map(json.loads, sys.stdin) if m.get("out_dir")}
[build] = [d for d in dirs if (d / "stitched_shaders.metal").exists()]
print(build)
')
python3 "$study/compact/rows.py" "$bindings"
```
