# Glassloom 0.3 control architecture

Use the same control when the user is doing the same thing. For example, selecting a lens finish is one choice in a group. Switching between destinations is navigation. Both can share a capsule, a traveling selection and a press response. They have different keyboard actions, accessibility roles and selection lifetimes.

## Choosing a control

| User action | Start with | Keep consistent |
| --- | --- | --- |
| Choose a value, filter or material | Picker or segmented picker | One bound value, arrow changes and cancellation |
| Navigate between destinations | Tab view | Stable destination IDs, back history, focus and tab lens motion |
| Find a record | Search with scopes and suggestions | One active editor, one selection and a highlight that follows the binding |
| Show content in place | Disclosure group | One toggle and an associated region. Closing returns focus if necessary. |
| Browse a hierarchy | Outline or sidebar list | Stable row IDs, parent and child navigation, expanded state |
| Edit a small aligned form | Intrinsic grid with keyed rows | Logical order, first baselines and the current editor during insertion |
| Scroll a large data set | Virtual list or table | A bounded set of visible rows and stable identity while scrolling |

## What runs where

macOS, Linux and Windows use the same [Rust controls](../crates/glassloom/src/lib.rs) with GPUI. A desktop app can opt into touch behavior without a second view tree. Web uses the iOS and iPadOS interaction references with HTML controls and browser input. The React bindings wrap the Web implementation. SwiftUI supplies comparison scenes.

The GPU renders the glass. Text measurement, input ownership, editing and accessibility need the host. A renderer change or a fallback to opaque material should leave the same controls reachable.

| Responsibility | Shared implementation | Host work |
| --- | --- | --- |
| Appearance | [Calibration](../crates/glassloom/src/calibration.rs), [Web profile schema](../ports/web/profile-schema.mjs) and [glass shader](../shaders/glass.wgsl) | Acquire approved artwork, choose a supported renderer, honor transparency settings and fall back safely |
| Measurement | [Grid placement](../crates/glassloom/src/collection/grid_layout.rs) compiles to native Rust and optional WebAssembly | GPUI and DOM measure actual children, supply guides, paint and route focus |
| Motion | [Menu phases](../crates/glassloom/src/menu/motion.rs) generate Web timing. [Spring comparisons](../scripts/check-springs) check both runtimes. | Deliver timestamps and cancellation, handle reduced motion and keep shadows appropriate to the host |
| Input | [Desktop gestures](../crates/glassloom/src/touch.rs) and [browser contact handling](../ports/web/contact.mjs) serve multiple controls | GPUI events and pointer capture, native scrolling, IME, focus, AppKit, UI Automation and AT-SPI |
| Presentation | One GPUI application default with local overrides | The developer picks density and interaction policy independently of the renderer |

## Touch behavior on a desktop

Apply the profile from startup or a settings handler. Restore `Desktop` the same way. Reapplying a profile is a no-op. The choice stays in the GPUI application and does not change when a mouse moves.

```rust
use glassloom::{GlassControlPresentation, gpui::App};

fn enable_touch(cx: &mut App) {
    GlassControlPresentation::Touch.apply(cx);
}
```

Touch selects 44 pt list and table rows, enlarged navigation link targets, touch feedback on tab drags and grip pickup for continuous touch sliders. Keep dense areas with `.row_size(GlassRowSize::Desktop)`. Use `.touch_target(false)`, `.tab_motion(GlassTabMotion::Automatic)` or `.touch_pickup(false)` for individual exceptions. Tab placement, momentum, keyboard navigation and adaptive contrast remain independent. See the [runtime example](../crates/glassloom/examples/control_presentation.rs) and [live Mac results](../evidence/verification/control-presentation/README.md).

## Sharing layout with Web

Give the grid a bounded parent. Use a stable row key where insertion can move a field. The ordinary equal-column grid remains available. The [browser setup](../ports/web/README.md#content-sized-grids) loads the same placement code on demand.

```rust
use glassloom::{GlassGrid, GlassGridRow, gpui::{Axis, div, prelude::*, px}};

let grid = GlassGrid::intrinsic("profile", 2)
    .spacing(px(12.), px(8.))
    .trailing_column(1)
    .row(GlassGridRow::new().key("location").cell("City").cell("Lisbon"))
    .row(GlassGridRow::new().key("rule")
        .unsized_axis(Axis::Horizontal, 2, div().w_full().h(px(2.))));
```

Use `.baseline(guide, child)` in place of `.cell(child)` when the first baseline is known. The guide is a distance from the top. Use `.direction(GlassLayoutDirection::RightToLeft)` for a mirrored grid. Keep logical row order unchanged. [See measured output and limitations](../evidence/verification/grid/shared/README.md).

## Audit on December 29, 2026

Run `python3 scripts/audit_interactions.py --json` to inspect the 134 catalog entries. The static plan names 123 directed simulator targets. The other 11 include desktop windows, commands and split views. The report lists direct helper calls in production source. A wrapper can use a helper indirectly. Use [progress.py](../scripts/progress.py) for actual verification counts.

On macOS 27.3.1, [the spring check](../scripts/check-springs) sampled 2,480 SwiftUI values and velocities. Maximum position error was below 0.000001 pt for Rust and Web. The Rust and Web button responses agreed within 0.000001 pt over 12,208 samples. Against recorded native button runs, mean width errors ranged from 0.536 to 1.554 pt. The holdout retap set matched 32 of 36 growth decisions above 1 pt. These measurements cannot establish display latency.

### Remaining differences to address

1. Pull to refresh has a [desktop release threshold](../crates/glassloom/src/refresh.rs) and [optional Web elasticity](../ports/web/refresh.mjs). Share the travel and return function next. Keep scroll arbitration and pointer cancellation with each host.
2. [Rust slider momentum](../crates/glassloom/src/slider_control/momentum.rs) and [Web slider momentum](../ports/web/slider.mjs) both encode a 99 ms projection and 100 units/s threshold. Replay identical contact clocks through both before moving these defaults into one profile. Include a hold, reversal and lost capture.
3. [Desktop material history](../crates/glassloom/src/adaptive_material.rs) and [Web luminance](../ports/web/luminance.mjs) maintain separate switching thresholds. Compare alternating dark and light samples near 0.099 and 0.103 with explicit per-control overrides. Keep the history local to each surface.
4. Repeat the new grid and profile checks on Windows and Linux. Physical touch, speech and frame presentation need separate evidence. The current desktop profile covers five control paths. Additional controls should adopt it only where the same interaction applies.
