# Planning glass over a changing background

Metal can reuse the geometry of a glass group while the pixels behind it change. [The renderer](../../../../patches/gpui-0.2.2-metal-plan.patch) still copies the current drawable and filters those pixels for each scheduled pass. This change saves CPU work before the copy. It does not change the shader, the number of copies or the presentation policy.

## Which work is reused

[The planner](../../../../patches/glass_region.rs) keeps the last group of up to 32 lenses in each renderer. The key includes drawable size, input order, all optical and geometric fields used by the planner and the eligibility bit for circular corners. A hit reuses the copy rectangles, levels and draw order. In this first version, changing one lens caused the planner to recompute its sampling and write bounds and rebuild dependencies across the whole group. The [subsequent motion study](motion/README.md) checks when the group can reuse the graph after a fractional movement. A different viewport or group length invalidates every footprint.

Individual buttons and thumbs take a direct path. They need neither the dependency graph nor a heap allocation. They also leave the previous group intact. An intervening label or paint still ends the run. Alternating groups can evict one another. No texture or drawable is retained by this cache.

## CPU measurements

[The benchmark](bench.rs) compared fresh planning with the renderer's reuse path on Apple M2 Max, macOS 27.3.1 (26C91), Rust 1.101.0. Each case first compared all output passes, including paint masks and mip levels, over 128 plans. The timing loop alternated execution order, discarded two warmup pairs and measured twelve pairs of 4,096 plans. Both paths used the same optical equations and input records. The moving lens advanced by quarter-pixel steps through 64 positions. A moving background alone leaves the control coordinates fixed.

| Lenses | Motion | Fresh median | Reuse median | Median paired CPU saving |
| ---: | --- | ---: | ---: | ---: |
| 1 | Thumb moving | 218.9 ns | 30.3 ns | 86.1% |
| 3 | One moving | 264.4 ns | 197.2 ns | 25.9% |
| 8 | One moving | 466.0 ns | 305.8 ns | 34.6% |
| 24 | Fixed | 1,607.1 ns | 83.9 ns | 94.8% |
| 24 | One moving | 1,614.6 ns | 1,136.0 ns | 29.6% |
| 24 | All moving | 1,708.4 ns | 1,785.0 ns | −4.5% |
| 32 | All moving | 2,539.7 ns | 2,700.3 ns | −5.9% |

In the [first run](paired.csv) and [repeat](repeat.csv), the 24-lens stationary group saved 94.8% and the single moving lens saved 29.6% and 29.7%. **When every lens moves, comparing and replacing the entire group adds work.** At 24 lenses the extra cost was about 77 ns per plan in the first run and 72 ns in the repeat. These figures cover planning alone for one group. Alternating groups, full scene CPU time, GPU time and display latency need separate measurements.

## Metal pixels

[The offscreen replay](../../../../reference/interaction/MetalRegion.rs) keeps the same planner between calls on its render thread. It overwrote the source with a contrasting color between reference and test draws to expose stale samples. The release shader ran on the same Mac.

- All [41 margin cases](offscreen/margins.json) and [156 circle layouts](offscreen/circles.json) matched fresh ordered snapshots on the same mip grid. The recorded results also match the [earlier radial study](../radial/offscreen/). A separate full-frame comparison with different texture origins showed at most one level of RGB error out of 255.
- All [192 moving photo pairs](offscreen/transfers.json) matched across four widths and both layouts. These compare trimmed and full transfers with shared sampling coordinates. The timing fields in that file compare transfer strategies, not the CPU cache.

## Foreground windows

On December 29, 2026, two sets of 32 windows compared the original probe at `12deefad1` with the revised planner at `333687321`. Both ran on the built-in 120 Hz display at 2× in Aqua with default contrast and transparency. Each set ran in both orders with three synchronized drawables, 24 separate lenses or three joined rows, 1080p or 4K drawable sizes, and ordered AppKit wheel events at 60 or 120 Hz. The same two executable hashes appear in both sets. The [offscreen host record](offscreen/environment.json) identifies the checkout at capture, before the local renderer edits were committed.

The [first set](first/results.json) and [repeat](repeat/results.json) each ran the independent and joined layouts in both orders. The table pools 16 windows per build and rate. Latencies are medians of window p95s from the wheel handler to Metal presentation. Actual rate divides the 1,904 first-presentation intervals by their total duration.

| Rate | Build | Handler p95 | Presented/s | Estimated missed slots | Missing warmups |
| --- | --- | ---: | ---: | ---: | ---: |
| 60 Hz | Original | 28.688 ms | 60.03 | 243 | 0 |
| 60 Hz | Revised | 28.653 ms | 60.02 | 281 | 0 |
| 120 Hz | Original | 42.422 ms | 116.16 | 63 | 0 |
| 120 Hz | Revised | 40.581 ms | 114.30 | 95 | 3 |

**All 7,680 measured positions appeared in order. No window met the latency budget.** No window submitted work in the final idle second. The revised build had lower median p95 at 120 Hz in both sets and delivered fewer positions per second in both. The 60 Hz gap count improved slightly on the second run after worsening in the first. These measurements give no basis for a general claim of smoother presentation. Slot estimates depend on the requested cadence and a variable-refresh panel. The 4K drawable exceeded the built-in display width. A physical 4K panel, physical input latency and comparisons against SwiftUI remain unverified here.

### First position

The 24 warmup steps are outside the latency calculation. Metal skipped step 1 on the revised build at 1080p and 120 Hz in forward order with [independent](first/forward-1920-independent-120-after.json) and [joined](first/forward-1920-shared-120-after.json) glass, then again with [independent glass](repeat/forward-1920-independent-120-after.json) on the repeat. The three draws completed on the GPU and returned zero presentation timestamps. The first step is counted as missing even though all subsequent updates appeared.

[Another 24 windows](startup/results.json) isolated 1080p and 120 Hz. Three rounds alternated which binary launched first, preserving the same hashes, work and display settings. The original showed the first position in 10/12 windows, the revised in 11/12. All 2,880 measured updates appeared, no idle submissions occurred and neither build met the p95 target.

Across all 88 paired windows the first position was missing six times, each on the second launch of a pair. In the isolated runs both builds missed it, so the evidence cannot pin the loss on the planner. Launch timing remains a candidate for a separate test with controlled intervals. The presentation check stays open.
## Reproduce

The first commands check the saved samples, verify hashes, recompute the frame metrics and check visibility of the first input. The last two commands rebuild the isolated CPU comparison.

```sh
plan=evidence/performance/metal/plan
python3 "$plan/measure.py"
python3 "$plan/measure.py" "$plan/repeat.csv"
python3 "$plan/check.py"
python3 "$plan/startup.py" "$plan/startup" --check-recorded
mkdir -p target
rustc --edition 2024 -O "$plan/bench.rs" -o target/plan-bench
target/plan-bench > target/plan.csv
python3 "$plan/measure.py" target/plan.csv
```

For new GPU comparisons on a Mac with Xcode and a 120 Hz display, build the trace-enabled release probe in separate checkouts of the two revisions above. Use `./scripts/prepare` and `cargo build --locked --release --features presentation-trace --bin glassloom-probe` in each. Set `BEFORE` and `AFTER` to the absolute paths of the resulting binaries. From the revised checkout, run these sequentially, keeping the windows focused and avoiding unrelated wheel input.

```sh
python3 scripts/ordered_wheel.py target/plan-first --capture "$BEFORE" "$AFTER"
python3 scripts/ordered_wheel.py target/plan-repeat --capture "$BEFORE" "$AFTER"
python3 evidence/performance/metal/plan/startup.py target/plan-startup --capture "$BEFORE" "$AFTER"
./scripts/replay-metal target/plan-pixels --transfers-only
```
