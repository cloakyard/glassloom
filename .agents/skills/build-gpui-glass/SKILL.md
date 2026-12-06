---
name: build-gpui-glass
description: Build and integrate GPUI Liquid Glass surfaces in this repository, calibrate changes against the native SwiftUI references, and verify renderer ports or showcase updates from recorded evidence.
---

Start in the repository root. Read [integration](../../../docs/integration.md) for the supported dependency and [the roadmap](../../../docs/roadmap.md) for the current backend or component gate. For a shader change, consult the geometry, image masks and benchmark conditions in [the study](../../../docs/research.md).

## Build a surface

Run `./scripts/prepare` before using Cargo in a fresh checkout. Build the minimal consumer with `cargo build --locked -p gpui-liquidglass --example surface`. Keep consumers and the surface on the same patched GPUI source. Make library changes in `crates/gpui-liquidglass`. Keep changes to generated `.deps/gpui` reproducible by maintaining the ordered patches consumed by `scripts/prepare`. Check both a fresh installation and an upgrade from the previous preview.

Place the material after the backdrop primitives and before its foreground children. Preserve the host’s layout, hit targets, keyboard behavior and accessibility roles. Use the opaque treatment for explicit reduced transparency. Keep macOS reference code in `reference/` and the probe so applications can depend on the Rust crate alone.

## Check an optical or renderer change

1. Pair it with the equivalent SwiftUI fixture. Keep frame, shape, label, backdrop, scale, key state, appearance and accessibility settings aligned. Use distinct chart positions and the held-out tonal steps.
2. Run `./scripts/compare-native` in a graphical macOS session. Inspect the original captures, the interior and rim metrics, and the foreground and displacement checks. Use `PYTHON` to select the environment documented in the integration guide. Keep existing evidence when adding a distinct OS or setting.
3. Keep the portable WGSL and Metal formulas aligned. Run `python3 scripts/check_wgsl.py` with the measurement dependencies. For timing changes, run `python3 scripts/measure.py <path-to-probe>`. Record adapter, backend and measurement conditions.
4. For Linux window work, run `./scripts/prepare-linux` and build `ports/linux/Cargo.toml`. Use `./scripts/compare-linux` to exercise X11 and Wayland at 1× and 2×. Run `GLASS_APPEARANCE=dark ./scripts/compare-linux` for the live portal transition and Dark Aqua comparisons. Read the adapter log and compare active-window material and rim scores for the three labeled SwiftUI fixtures. To compare fresh Aqua captures, run the native probe with `GPUI_GLASS_REFERENCE_APPEARANCE=light`, then pass its output directory to `ports/linux/verify.py --native` alongside the Linux captures.
5. For a new backend, exercise a real GPUI window on the target OS. Test ordering, clipping, resize and recovery. Distinguish offscreen shader results, opaque fallback and integrated glass in the roadmap.

For focus changes, run `./scripts/compare-native --activation` for same-app windows and `--app-switch` for a separate foreground process. For contrast changes, run `--contrast standard` or `--contrast increased` in a matching macOS session. Check the SwiftUI environment and the system preference in the recorded conditions. For Metal contrast changes, grade both idle transitions and the increased-contrast focus suite. Compare the shared WGSL against the active and inactive live frames with `scripts/check_wgsl.py INCREASED_RUN/light --inactive FOCUS_RUN/light` and repeat for dark. The [integration guide](../../../docs/integration.md#measure-increase-contrast) covers paired runs on the same Mac.

## Check control behavior

Run `./scripts/compare-groups` for a horizontal toolbar pair. Match the layout gap, container spacing, member diameter and appearance independently. Grade the central bridge, full silhouettes, displaced backdrop and separate click counters. Run `./scripts/compare-linux --toolbar` in light and dark for AT-SPI actions and real X11 and Wayland captures. Add `--three` to either toolbar replay to grade both joins and the center reset. Use `--mixed` for unequal circles in a row and `--vertical` for a column. Grade both edge-gap midpoints and keep dark face overlap separate from the outer silhouette. Check the shifted stripes and the individual buttons in screen coordinates. Use `./scripts/compare-groups --motion` for animated gaps. Use `--reduced` for app-local disabled animation and `--system-reduced` with the desktop preference already enabled. Record which source disabled motion. Compare actual command and presentation times, the center gap and the bridge separately. Repeat the run to expose variation around reversal. Retain the lossless frame atlases and timelines. Generate the optional videos with `python3 scripts/verify-group-motion.py RUN --video`.

Run `./scripts/compare-picker` for segmented selection. Check the pressed segment, committed value, callback count and keyboard focus ring independently. An outside release and reselecting the same option both preserve the value. Keep the macOS pointer captures alongside the iPhone touch measurements. Use `ports/linux/verify-picker.py PID` on X11 and Wayland to exercise the radio group in a running example.

Run `./scripts/compare-button` for the desktop push button. Compare the two appearances on both backdrops and inspect the external accessibility client's action counts. For the focused SwiftUI keyboard comparison, use a session with Keyboard Navigation on. The optional `--keyboard-navigation` flag changes a desktop-wide preference and restores it on exit. For Linux input changes, run `ports/linux/verify-button.py` against a freshly opened example on both X11 and Wayland.

Run `./scripts/compare-pointer` for SwiftUI pointer and GPUI thumb captures. Use `./scripts/compare-touch` for XCTest drags on a disposable iPhone simulator with Reduce Motion off and on. Match control type, input, gesture phase, value and artwork separately. Preserve the host hit area and keyboard path while animating the glass. Update the [behavior coverage](../../../docs/research.md#liquid-glass-behavior-coverage) with measured properties and open comparisons.

## Update the showcase

Use matched files under `evidence/macos/` and `evidence/macos/dark/` for visual comparisons. Fit dark optics with the chart and gray ramp. Preserve the shifted chart and tonal steps for validation. Generate the 21-frame strength atlas with `scripts/pack_strength.py` from a verified capture. Clear and Regular have direct SwiftUI equivalents. Frosted uses the native composition in `reference/SwiftUIGlass.swift`; intermediate percentages use GPUI capture pixels. Keep the same crop and embedded color profile across paired images. Rebuild with `pnpm --dir site build`; check all strength stops, preset comparisons, keyboard control, mobile width and dark appearance. When a milestone advances, update the integration guide, roadmap and README against the observed results.
