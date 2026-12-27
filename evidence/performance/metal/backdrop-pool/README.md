# Reusing Metal backdrops across mixed controls

On December 27, 2026, an Apple M2 Max running macOS 27.3.1 (26C91)
encoded synthetic rows of 2× capsules on a 1920 × 1088 offscreen texture.
The [renderer patch](../../../../patches/gpui-0.2.2-metal-backdrops.patch)
retains up to eight distinct texture allocations, subject to the existing
one-drawable limit on base pixels. Lookups use cached dimensions,
format and mip count. Every use blits the current source pixels.

With strict least-recently-used eviction, nine sizes recurring in order
would miss every time. The [replacement policy](../../../../patches/gpui-0.2.2-metal-backdrop-scan.patch)
evicts the oldest size on the first miss in a full pool. The next two
consecutive misses use that same slot. A hit immediately protects its
texture and restarts ordinary eviction. Each run of three consecutive
capacity misses retires at least one old size. Pixel pressure always removes old sizes first.

## CPU cost

Each number is the median CPU time in nanoseconds per snapshot across
20 paired samples. Each pair alternates which renderer runs first.
The baseline has four entries and ordinary least-recently-used eviction.
Each command buffer contains one pass per size in paint order. Four
warmup pairs precede timing.

| Recurring sizes | [First](first.json) before | After | [Repeat](repeat.json) before | After | Warm allocations per frame, before → after |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 20,826 | 21,674 | 12,742 | 12,728 | 0 → 0 |
| 4 | 21,151 | 22,210 | 9,322 | 9,188 | 0 → 0 |
| 5 | 25,347 | 12,748 | 16,529 | 9,164 | 5 → 0 |
| 6 | 22,444 | 11,502 | 15,732 | 8,436 | 6 → 0 |
| 8 | 25,549 | 13,117 | 15,520 | 8,056 | 8 → 0 |
| 9 | 20,874 | 13,634 | 15,027 | 9,872 | 9 → 2 |
| 10 | 19,071 | 13,528 | 15,310 | 10,258 | 10 → 3 |
| 12 | 17,811 | 13,750 | 15,005 | 11,723 | 12 → 6 |
| 16 | 18,085 | 15,543 | 14,545 | 13,134 | 16 → 12 |

At five, six and eight sizes all 120 pairs improved. The median
within-pair CPU reduction ranged from 44.9% to 50.6% across those six
runs. At nine, ten and twelve sizes all 120 pairs also improved, by
21.6% to 34.7% on the same measure. Sixteen sizes improved in 39 of
40 pairs. The one- and four-size rows show small or mixed changes.

Other GPU tests paused for these samples. A software Linux test was
finishing near the start. Absolute times varied between runs. Each
percentage uses the median of the individual paired reductions, so
it can differ from a ratio of the medians in the table.

At eight sizes the larger pool cost an additional 1,474,560 retained
bytes, from 2,752,512 to 4,227,072, including mip levels and Metal alignment.
Replacing all eight sizes with another eight needed 8, 6, 2 and then 0
allocations over successive frames. Strict eight-entry LRU could warm
the replacement row in a single frame. A separate scan through 32
unique sizes missed every time and discarded all original entries.

The [large batch](bulk.json) places all 90–96 snapshots of a sample in
a single command buffer. Nine recurring sizes improved in all 20 pairs
with a median reduction of 32.5%. This case had slowed down during an
earlier experiment with strict eight-entry eviction.

[First](busy/first.json), [repeat](busy/repeat.json) and [bulk](busy/bulk.json)
runs during concurrent builds, simulator and Python work are retained
separately. Timing varied sharply under load. At nine sizes the median
paired CPU change ranged from a 1.0% increase to a 38.3% reduction across
the two frame runs. Allocation counts stayed identical across runs.

## Scope and checks

The [driver](measure.py) reverses both patches in a temporary directory
and extracts both production snapshot methods. The [probe](probe.rs) uses
the Rust region planner and private Metal textures with changing source
origins. Each slot adds 32 pt to a 48 × 48 pt lens. Timed snapshot widths
range from 192 to 1,152 pixels in 64-pixel steps. The height is 192 pixels.
A sample encodes as many complete frames as fit within 96 passes.
CPU timing includes allocation, encoding blits and requesting mip generation.
GPU completion waits, readback and command buffer creation are outside the
clock. The fixture omits scene layout, input, drawing the lenses and display
presentation. It cannot show end-to-end latency or a lead over SwiftUI.

Metal API Validation passed 89 comparisons covering 433 mip levels and
77,372,608 bytes. Checks include reusing a deeper chain for Clear, format
changes, eviction order and shrinking the viewport on a hit. For aligned
copies every requested mip was compared in full. For two partial copies
the probe compared only a valid central 4 × 4 tile per level. Separate
offscreen shader replay passed 31 margin checks and 192 paired comparisons
at 1080p, 4K and neighboring sizes. That replay uses its own snapshot
cache and checks optical margins independently.

## Reproduce

On any platform the first loop checks the archived pair structure,
measurements, allocation counts and patch and test template digests.
On Mac the remaining commands use a prepared checkout and a clean
Cargo target with one build each of the Metal and Objective-C bindings.
The probe itself compiles with optimized rustc. Both arms share those
same development dependencies.

```sh
s=evidence/performance/metal/backdrop-pool
for file in first repeat bulk busy/first busy/repeat busy/bulk; do python3 "$s/measure.py" "$s/$file.json" --check; done
./scripts/prepare
CARGO_PROFILE_DEV_DEBUG=0 CARGO_INCREMENTAL=0 cargo build --locked -p glassloom --lib
profile="${CARGO_TARGET_DIR:-target}/debug"
MTL_DEBUG_LAYER=1 python3 "$s/measure.py" --profile "$profile" --verify
python3 "$s/measure.py" target/first.json --profile "$profile"
python3 "$s/measure.py" target/repeat.json --profile "$profile"
python3 "$s/measure.py" target/bulk.json --profile "$profile" --bulk
./scripts/replay-metal target/transfers --transfers-only
python3 scripts/transfer_report.py target/transfers
```
