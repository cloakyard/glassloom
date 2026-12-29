# One grid layout on Metal and Web

Glassloom 0.3 on macOS 27.3.1 (26C91), Apple M2 Max, Xcode 27.3. The [GPUI host](../../../../crates/glassloom/src/collection/intrinsic.rs) and [browser adapter](../../../../ports/web/intrinsic-grid.mjs) measure their children and pass the results to the same [Rust layout](../../../../crates/glassloom/src/collection/grid_layout.rs). Web loads this pass as WebAssembly on request. Controls retain their own hit targets, focus and accessibility.

## What changed

A raised first baseline used to displace the centered grid by 13 pt in [72 automatic CSS measurements](../web/README.md). The common layout keeps each row at its tallest natural height. A guide can project above the row. The shared run removed the explicit CSS height proposal and used the measured cells and guides.

The [SwiftUI reference](../web/swiftui/) covers a 440 × 312 pt frame at 2×, light and dark appearances, both reading directions, centered and bottom alignment, spans, horizontal and vertical fill, and insertion and removal of a short row. No implicit animation was requested.

| Comparison | Result |
| --- | --- |
| [GPUI on Metal](mac.json) | All 36 frames matched within one sRGB channel level. The verifier converts the embedded display profile and crops the content at (40, 34) pt inside the 520 × 380 pt window. All 360 simulated pointer probes at SwiftUI cell centers and empty positions agreed. |
| AppKit accessibility | Two live fields over six steps retained labels, values and keyboard focus through insertion, Tab, deletion of the extra row and Shift-Tab. The GPUI editable rectangle sits 1 pt inside each SwiftUI border. All 12 observations matched with this explicit inset. |
| [Chromium, Firefox and WebKit](web.json) | 216 captures matched within one channel level across ordinary and reduced motion. All 648 geometry observations, 2,160 pointer hits, 72 editor states and 24 emulated taps passed. |
| Browser lifecycle | In every browser and appearance, moving a cell between grids preserved its new placement. Destroying a stale instance left the new instance intact. Changes to inherited direction and border width reflowed the cells. Invalid vertical fill with a baseline was rejected. |

[Windows and Ubuntu](../guests/README.md) ran the same scene with native pointer and accessibility checks at 1×.

These checks cover bounded, explicitly sized cells and supplied first baselines. Long wrapped content, fractional browser measurements, screen reader speech, physical touch and presentation latency remain outside this comparison.

## Repeat

Use the prepared development checkout. Install NumPy and Pillow in the active Python environment. On a Mac with a 2× display, allow the probe and the accessibility client to inspect their own test windows. The desktop capture takes an unused output path. The browser replay needs the site dependencies and its three Playwright browsers.

```sh
cargo build --locked -p glassloom-probe
scripts/capture-grid-desktop target/grid-mac
node site/scripts/test-grid-parity.mjs --shared
rustup target add wasm32-unknown-unknown
scripts/build-grid-wasm target/grid-core.wasm
node scripts/check-grid-wasm.mjs target/grid-core.wasm
```

The last check compares 128 placements and invalid inputs across the bundled module and a fresh build. Run `scripts/build-grid-wasm` without an argument to regenerate the shipped file. To refresh the independent reference, run `scripts/capture-grid-reference target/grid-native` and inspect the captures before replacing the saved fixtures.
