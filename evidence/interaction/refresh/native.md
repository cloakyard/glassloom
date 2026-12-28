# Aperture on macOS

On December 28, 2026, the [Aperture](../../../crates/glassloom/examples/aperture.rs) audit found nine separate buttons for three mutually exclusive choices. Scene, Material and Lens shape now use [GlassSegmentedPicker](../../../crates/glassloom/src/picker.rs) with custom content on the existing backplates. Each group has one keyboard stop. Its inset capsule follows the drag while the scene or lens keeps its committed value. The fixed-size layout skips shaping the accessibility labels for width.

## Hidden Metal replay

The run used macOS 27.3.1 (26C91), Apple M2 Max, Rust 1.101.0 and a 1120 × 740 pt window at 2×. A temporary copy of the example used the [inspection patches](../../../reference/inspection/) to dispatch synthetic GPUI mouse, keyboard and direct touch events, simulate activation and read the private Metal texture. Each step checked the three committed indices. **43 of 43 checkpoints passed** on the final run.

| Input | Observed result |
| --- | --- |
| Mouse drag from Clear through Regular to Frosted | Clear remained committed at all three moves. Release committed Frosted. |
| Touch drag from Circle through Tile to Capsule | The shape changed only at lift. |
| Touch drag from Whitewater to Spectrum, cancel, then drag to Blue hour | Cancellation preserved Whitewater. The second release selected Blue hour. |
| Escape during a mouse drag, a direct drag and a pending touch tap | Each late release preserved Frosted. Before the fix the mouse release selected Clear because keyboard focus was still on the canvas. |
| Reset, tap Regular, then deactivate and reactivate during a shape drag | The tap committed Regular. The late release left Circle selected. |
| Advance focus to Material, press Right, then Space | The focus ring moved first. Space changed Regular to Frosted. |

An in-process check of the AppKit accessibility peers observed three labeled radio groups, each with three labeled radio buttons at least 44 × 44 pt and exactly one selected value. No VoiceOver speech, physical input, display timing or matching SwiftUI recording was checked. [Earlier guest captures](../aperture/README.md) predate this picker change.

## Build and package

All 440 library tests passed, including two new regressions for partial travel, reversal, clipping and interruption. Repeat the picker tests with `cargo test --locked -p glassloom --lib picker::tests`.

The ARM64 app used the uninstrumented development build. Its existing property list, asset catalog and icon matched byte for byte. `codesign --verify --deep --strict` passed on the local app and a fresh extraction of the ZIP. The build has an ad hoc signature and no notarization.

The SHA-256 of `Aperture-macOS-ARM64.zip` was `f2e0b3798d87cea64343ba4823769bc187d19fc02be5e125e30ab686bac68dd1`.
