# Gradient rasterization on a cache miss

The [Rust painter](../../../crates/glassloom/src/gradient.rs) now samples one row for a horizontal gradient. Vertical gradients fill each row with one sampled color. Diagonal, radial and angular gradients project the columns once and reuse them across rows. Angular sweeps wrap the bounded angle with additions and subtractions while preserving the seam blend. Color interpolation, stop order and the raster cache are unchanged.

Changing the colors, geometry or size can require a new raster. Drawing an unchanged cached gradient already skips this work. The temporary column buffer costs four bytes per column on the diagonal, radial and angular paths, up to 8 KiB at the 2,048 pixel raster limit.

## Time for a 1,280 × 720 image

Each duration is the median time for one rasterization in milliseconds. Measurements include allocating and dropping the image, generating the perceptual color ramp and drawing all pixels.

| Fill | [First run](first.csv), previous → revised | [Repeat](repeat.csv), previous → revised |
| --- | ---: | ---: |
| Horizontal | 2.723 → 0.170 | 2.196 → 0.169 |
| Vertical | 2.266 → 0.173 | 2.231 → 0.171 |
| Diagonal | 2.243 → 1.502 | 2.267 → 1.551 |
| Radial | 4.423 → 2.442 | 4.368 → 2.404 |
| Partial angular | 12.424 → 8.803 | 11.914 → 8.731 |

At 320 × 224 pixels, the horizontal fill ran 2.86–3.01× faster. Across all three sizes and five fills, the revised painter finished sooner in 353 of 360 paired batches. The first run had more timing variation. The angular fill can still take longer than one 120 Hz refresh interval at the largest size. This measurement excludes cache lookup, image upload, composition, display and input latency.

## What was checked

On December 29, 2026 the [fixture](measure.rs) ran on an Apple M2 Max with macOS 27.3.1 (26C91), Rust 1.101.0 and image 0.25.10. It used synthetic sizes and stops including the [gradient example](../../../crates/glassloom/examples/gradients/scene.rs). Both painters were compiled together in release mode, using the same color math and image buffer type. Each batch alternated which painter ran first. Three warmups preceded twelve timed pairs per geometry and size. Other development work shared the machine during these measurements.

Each run compared all four channels of **15,035,904 pixels** against `c51a30c86`, with no differences. Seven image sizes, eighteen projections and four color sets exercise one-pixel dimensions, reversed and degenerate segments, off-center rings, duplicate stops, translucency, tiny and complete sweeps, and the angular seam. The separate [SwiftUI comparison](../../interaction/gradients) measures appearance. The CPU benchmark covers the shared Rust path on this Mac. Windows and Linux timing remain unmeasured.

A [fresh Mac comparison](macos.json) used the release build, Xcode 27.3 and the SwiftUI reference on a 2× display with standard contrast, motion and transparency. Across six gradients, the highest tile mean absolute error was 1.369 channel levels on opaque fills and 3.300 on translucent fills in light appearance. In dark appearance the maxima were 1.335 and 1.452. Both themes restored the original pixels after changing the fills. This comparison uses four scripted display states. Moving artwork and physical input latency remain outside the test.

## Reproduce

The first command regrades both saved files. A fresh run needs Git history including the baseline, Cargo and the pinned image crate. Use an unused output filename. The temporary build is discarded after measurement.

```sh
python3 evidence/performance/gradient-raster/run.py
python3 evidence/performance/gradient-raster/run.py --capture target/gradient-time.csv
cargo test -p glassloom --locked --lib gradient::tests
# In a logged-in Mac session on a 2× display
scripts/compare-gradients
```
