# Touch onset on Search, Back and Close

**The largest mean error for a single contact fell from 0.889 to 0.770 CSS px in Chromium.** All six repeated Back contacts now satisfy the existing 0.8 px limit. Across the 16 contacts, each mean improved in both layout directions in Chromium 161.0.8219.4, Firefox 162.0.1 and WebKit 27.2. No contact's peak error increased.

The [paired browser run](paired.json) compares `glassloom-0e13aa3f48e8caa2` and `glassloom-ee23b82b94815bfd` on macOS 27.3.1. The table gives mean absolute radius error in CSS pixels for Chromium left to right. Each sample contributes once, including repeated positions. Browser results differ by less than 0.002 px in each group.

| SwiftUI contact | Samples | Earlier | New |
| --- | ---: | ---: | ---: |
| [Back, two taps and a hold](../../search-apple/back/phone/trace.csv) | 37 | 0.334 | 0.296 |
| [Close, two taps](../../search-apple/close/close.csv) | 21 | 0.517 | 0.466 |
| [Back, four more taps and two holds](../../search-apple/back/phone/repeats/trace.csv) | 77 | 0.390 | 0.339 |
| [Search, first rise of five taps](../../search-apple/back/phone/repeats/search.csv) | 46 | 0.307 | 0.210 |
| All contacts | 181 | 0.372 | 0.312 |

## Motion and tradeoffs

The [Web](../../../../../ports/web/spring.mjs) and [Rust](../../../../../crates/glassloom/src/navigation/pressure.rs) controllers use one touch response. During the first 80 ms, let *t* be elapsed time divided by 80 ms. Add *0.75 × t² × (1 − t)²* times the initial distance to the held size. This advances a resting rim by up to 0.375 px at 40 ms. The correction and its slope are zero at both ends. An early release, cancellation or second touch inherits the position and velocity at that instant. The original 260 ms spring, tint timing, hit bounds and activation remain in place.

At the recorded times the analytical radius moved closer to SwiftUI on 64 samples, farther away on 9 and stayed unchanged on 108. The largest regression was at 28.3 ms on the second Close tap. The expected radius was 25.17 pt and the absolute error rose from 0.216 to 0.529 px. To check these counts, evaluate the original zero-velocity spring with 0.38 bounce at the same elapsed times, then add *6 × t² × (1 − t)²* CSS px for the first 80 ms. Keep the unrounded radii until after comparison.

The worst frame still differs by 2.288 px when Back turns at release. The measured return paths for 100 and 300 ms Back contacts and a 220 ms Close hold were unchanged. Earlier releases can carry more speed. In the 20 ms release test, the radius at 60 ms increased from 26.446 to 26.999 px. A second grip during compression at 380 ms increased the radius at 414 ms from 24.874 to 25.289 px. Neither turn has a corresponding physical-device capture.

## Measurement limits

The SwiftUI recordings used portrait iPhone 17 simulators on iOS 27.3 and XCTest taps or 300 ms holds. The [browser test](../../../../../site/scripts/test-search-pressure.mjs) uses synthetic touch, a controlled clock, a 402 × 874 viewport and the opaque renderer. It compares DOM bounds with the native rim at one CSS pixel per point. It starts at the last sample within 0.2 pt of rest. Back and Close include the inferred release frame. Search stops at the first maximum because its later dip and second rise have no reliable release timestamp. One [Search recording](../../search-apple/back/phone/repeats/README.md) starts after lift and is excluded.

These recordings informed the change. New touches are needed to test it independently. This comparison does not measure display latency, optical borders, tablet motion or physical input.

Run from the repository root with both packages extracted and the site's Playwright browsers installed.

```sh
GLASSLOOM_WEB_PACKAGE=/path/to/current node site/scripts/test-search-pressure.mjs \
  --compare /path/to/earlier target/paired.json
node --test ports/web/spring.test.mjs
cargo test --locked -p glassloom --lib navigation::pressure
```
