# Preparing Metal paths without temporary vectors

At `c2449d609` the uploader wrote path vertices and composite rectangles directly to GPUI's mapped Metal instance buffer. It checked the full range before writing and computed the clip once per path. Paths at different draw orders still resolve to a single rectangle so transparent overlaps are composited once. This is independent of the [multisample texture change](../transient-paths/README.md).

## CPU work per batch

On an Apple M2 Max, macOS 27.3.1 (26C91), Rust 1.101.0, the [first run](first.csv) and [repeat](repeat.csv) each alternated the order for two warmup and twelve timed pairs. Both versions filled the same 2 MiB managed Metal buffer starting at byte 256. Every measured pair improved. The speedups are medians of the ratios within pairs. Times in the table are medians in nanoseconds per batch from the repeat.

| Synthetic batch | Vertices | Composite rectangles | Before, ns | After, ns | First | Repeat |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Triangle | 3 | 1 | 61.6 | 19.1 | 3.35× | 3.24× |
| Curve | 192 | 1 | 950.3 | 357.4 | 2.59× | 2.58× |
| Eight indicator paths | 288 | 8 | 1,960.4 | 546.7 | 3.60× | 3.58× |
| 24 disjoint paths | 2,304 | 24 | 12,989.0 | 5,388.5 | 2.40× | 2.42× |
| 24 overlapping paths | 2,304 | 1 | 13,014.5 | 5,419.5 | 2.35× | 2.40× |
| 64 overlapping paths | 12,288 | 1 | 61,017.8 | 28,807.2 | 2.08× | 2.12× |

The [driver](measure.py) reverses just the upload patch in a temporary copy and extracts the old vector loops, actual vertex and sprite layouts and instance buffer type. The [harness](bench.rs) mirrors private path inputs with synthetic coordinates, colors and clip bounds. The dense case avoids a temporary copy of 1,277,952 vertex bytes and 16 sprite bytes per batch. The number of bytes sent to the final buffer is unchanged. Each timing excludes path tessellation, GPU execution and presentation. The [live scene](../path-scenes/README.md) records CPU encoding, GPU execution and presentation separately.

Before timing, the harness compares both complete buffers byte for byte, including alignment gaps and untouched space. It checks empty input, an empty vertex list, a buffer ending exactly at the last sprite, a one-byte shortfall for each uploader and offset overflow. Failed writes must leave the buffer untouched.

## Actual windows

The [captured hashes and pointer results](windows.json) cover the original `c42ee5a58` release probe and the revised renderer at `c2449d609` with presentation tracing. In light and dark appearances, **all 44 full-window RGBA8 comparisons matched exactly**. Synthetic AppKit hit sequences and SwiftUI comparison reports also matched. The revised run enabled Metal API Validation. These captures test both renderer changes together, with active 2× windows and standard contrast, transparency and motion. They preserve the recorded differences from SwiftUI, including stroked edges.

## Reproduction

Run the first command on any host with Python 3. On a Mac with a prepared tree and the release build, run the second command to time a fresh comparison. Use a single variant of the release GPUI and Metal libraries. This comparison keeps the original 104-byte vertex layout. When the current tree contains the [compact layout](../compact-paths/README.md), the driver reverses the layout patch in scratch space and restores the original uploader from Git history at `c2449d609`. A prepared checkout of that revision can also be supplied directly with `--gpui /path/to/previous/.deps/gpui`.

```sh
study=evidence/performance/metal/path-upload
python3 "$study/check.py"
python3 "$study/measure.py" --release "${CARGO_TARGET_DIR:-target}/release" > target/path-upload.csv
```

Build each probe with `./scripts/prepare` and `cargo build --release --locked --features presentation-trace`. Run `./scripts/compare-paths "$probe"` and `./scripts/compare-shapes "$probe"` for each, where `probe` names the release binary. Save the four printed capture folders. Compare both whole windows with Pillow installed.

```sh
python3 "$study/windows.py" --paths "$paths_before" "$paths_after" --shapes "$shapes_before" "$shapes_after"
```
