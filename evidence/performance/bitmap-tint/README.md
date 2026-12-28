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
