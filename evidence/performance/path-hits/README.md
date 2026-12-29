# Testing a point against curved paths

[GlassPath::contains](../../../crates/glassloom/src/drawing.rs) counts crossings of a horizontal ray. Each Bézier segment lies inside the convex hull of its controls. If every control, including both endpoints, lies on the same side of the scan line, its chords cannot change the crossing count. The revised test skips those branches at every depth. Dashing still uses the complete curve. The half-open edge convention is unchanged.

Two independent runs on an Apple M2 Max, macOS 27.3.1, ARM64 Rust 1.101.0 with `-O` measured median nanoseconds per point. Each run alternated order across 12 pairs of 4,096 points. Times cover CPU point classification only.

| Input | [Initial run](timing.csv) | [Repeat](repeat.csv) |
| --- | ---: | ---: |
| Cubic and two quadratics around a rectangular hole | 1,176.8 → 121.6 | 1,169.4 → 120.5 |
| Eight closed wave contours | 2,931.2 → 228.3 | 2,929.0 → 224.6 |
| Rectangle with no curves | 13.3 → 13.7 | 14.2 → 14.3 |

The [runner](run.py) extracts the working tree's path commands, hit function and subdivision code. Its [harness](compare.rs) uses two f32 coordinates for a standalone build. The baseline disables the scan line test at both curve call sites. For each of the three paths it checks both fill rules at 163 × 139 points with integer and fractional origins. All 271,884 decisions agreed in each run. The rectangle showed no speedup. Timing excludes UI dispatch, rasterization and presentation.

The [mounted Mac replay](../../verification/canvas/mac/README.md) produced identical reports before and after the change, including press cancellation, contour hits and dashed curves. The [Windows and Ubuntu drawing replays](../../verification/canvas/guests/README.md) used the optimized build. Only the Mac CPU probe measures execution time.

Run from the repository root with Python 3. The second command compiles a fresh probe using the repository's Rust toolchain and requires an unused output path.

```sh
python3 evidence/performance/path-hits/run.py
python3 evidence/performance/path-hits/run.py --capture target/path-hits.csv
```
