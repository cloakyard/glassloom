# Bitmap tint cost

[`GlassImage::tinted`](../../../crates/glassloom/src/bitmap.rs) now builds the
straight-alpha BGRA output directly from the source mask. This removes a full
copy of the input. An opaque tint keeps each original alpha byte.

On December 28, 2026, the revised loop took less CPU time in all 294 paired
batches on an Apple M2 Max running macOS 27.3.1 (26C91) and Rust 1.101.0
with `-O`. The table shows the median time per bitmap, including allocation
and drop. The [original output](results.txt) covers all seven sizes.

| Size | Tint alpha | Previous | Revised | Time saved |
| --- | ---: | ---: | ---: | ---: |
| 64 × 40 | 128 | 550 ns | 415 ns | 24.5% |
| 64 × 40 | 255 | 565 ns | 221 ns | 60.8% |
| 3840 × 2160 | 128 | 1.988 ms | 1.372 ms | 31.0% |
| 3840 × 2160 | 255 | 1.975 ms | 0.951 ms | 51.8% |

Run from the repository root with Python 3 and stable Rust.

```sh
python3 evidence/performance/bitmap-tint/run.py
```

The [runner](run.py) compiles the previous loop from `07ba796d2`, included
inline, alongside the current helper in a temporary directory. It runs the
production unit test over every source and tint alpha pair. It then compares
all bytes at seven alpha values per size, using deterministic input starting
one byte into the allocation. Both timed functions receive identical inputs
through `black_box`. The first function alternates each round. Four warmups
precede 21 measured pairs per size and tint. Savings use the two medians.

The benchmark reuses each source. System load and cache contents can affect
timing. Image decoding, GPU upload, rendering and end-to-end frame latency
are outside the measurement.

## Live image checks

On the same Mac, the image example passed against a fresh SwiftUI reference
in light and dark appearances at 2×. Linux ARM64 used the [recorded SwiftUI
reference](../../interaction/images) with X11 and Wayland on stock Mesa
25.0.7 llvmpipe. The tests use scripted layout changes and strength steps.
The largest channel errors below include original, opaque and half-opacity
template swatches on a 0–255 scale. All ten runs restored the original
artwork exactly. Both strength sweeps passed in both appearances.

| Window | Maximum edge error | Light swatch error | Dark swatch error |
| --- | ---: | ---: | ---: |
| macOS 2× | 0.5 pt | 1.46 | 1.13 |
| X11 and Wayland 1× | 0.5 pt | 0.76 | 0.65 |
| X11 and Wayland 2× | 0 pt | 0.76 | 0.65 |

The first X11 run failed because both scales still showed overflow at the
450 ms sample. The [capture script](../../../ports/linux/capture) now keeps
that first PNG and waits for a change without sending the key again. All
four X11 repeats needed one more sample. Each `glass-first.png` matched
`overflow.png` byte for byte, and each `glass.png` matched the later
`strength-glass.png`. Wayland needed no retries. The first-draw timing test
is separate and never uses these retries.

Run from the repository root with a graphical Mac session and Docker.
Use empty output directories for each Linux run. Check `results.json` for
the measurements and `chart-settle.tsv` for the number of additional samples.

```sh
scripts/compare-images
scripts/compare-images --strength
GLASS_APPEARANCE=light scripts/compare-linux --images target/images-light
GLASS_APPEARANCE=dark scripts/compare-linux --images target/images-dark
```
