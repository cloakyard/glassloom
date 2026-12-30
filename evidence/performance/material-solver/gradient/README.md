# Choosing a material over moving gradients

The [shared appearance history](../../../../crates/glassloom/src/adaptive_material.rs) took **350.5 and 351.7 ns** per decision across 64 fractional samples from a photograph, down from 958.1 and 951.3 ns. The new code won 31 of 32 paired rounds. Both runs matched all 65,536 successive decisions from `128822e4d`, including resets after an invalid sample. These CPU timings cover the appearance decision alone. The ink and opacity search still runs separately.

## Why the shortcut preserves the result

When the first two samples have fractional channels, a long gradient previously needed three continuous sRGB transfers per pixel. A first pass now estimates each channel with `x² × (0.7 + 0.3x)`. The Rust interval test checks the opposite endpoints of 4,096 closed subintervals. Both curves increase, so those comparisons bound the error inside each interval. The bound is below 0.004. Positive normalized luminance weights and averaging preserve it. The code uses 0.005 of margin and limits the first pass to 8 through 1,048,576 samples to keep accumulation error small.

The estimate can select dark only below 0.094 and light only above 0.108. The original switching limits are 0.099, 0.101 and 0.103 depending on the previous tone. Inside the wider band the resolver repeats the exact continuous calculation in its original order. The output remains a tone, never an approximate luminance. All colors must be opaque, finite and in range, even the last point on a bright surface.

An initial trial cost about 17% extra on a narrow gray ramp when both passes ran. The final code bypasses the estimate when the first color is already close to the switching band. A mixed gradient starting farther away can still pay for both passes.

## Timing and limits

On December 30, 2026 the Apple M2 Max ran macOS 27.3.1 (26C91) and native Rust 1.101.0 with `-O`. The [ramp replay](ramp.rs) alternates execution order across 32 rounds per row, each with 2,048 calls per implementation. Each call processes 64 samples at one of 64 scripted positions. The comparison also checks each position in both directions. The table reports the median percentage change within paired rounds. Concurrent tests shared the Mac, so the separate medians in the [raw](paired.ramp.csv) [runs](repeat.ramp.csv) can differ substantially from paired ratios.

| Input | CPU time change, first run | Repeat | Faster pairs |
| --- | ---: | ---: | ---: |
| Dark gradient | −78.8% | −81.6% | 63/64 |
| Bright gradient | −79.1% | −80.9% | 64/64 |
| Dark to light | −73.4% | −73.6% | 63/64 |
| Narrow gray near switching limits | +0.4% | +0.6% | 19/64 |
| Bright with invalid last point | −79.2% | −83.0% | 63/64 |
| Byte-only gray | +1.6% | +1.0% | 25/64 |

The [existing history harness](../history.rs) generated the [first](paired.csv) and [second](repeat.csv) photograph runs. It samples 24 positions across four photos and applies fractional RGB gains in the gradient case. Plain byte photos went from 319.5 to 322.1 ns and from 317.8 to 319.7 ns. The combined ink and material measurements varied across runs. These results do not establish a GPU, frame-rate or physical input improvement. No Web or platform-specific rendering code changed in this optimization.

## Reproduce

From the root of a prepared checkout, inspect the saved pairs with the first command. Fresh runs require Pillow, Rust and the baseline commit in local Git history. Each capture writes both CSV files to new paths.

```sh
d=evidence/performance/material-solver/gradient
python3 "$d/check.py"
out=$(mktemp -d)
python3 "$d/check.py" --capture "$out/first.csv"
python3 "$d/check.py" --capture "$out/second.csv"
cargo test --offline --locked -p glassloom --lib adaptive_material
```
