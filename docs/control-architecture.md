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

## Shared control defaults

Rust defines 20 values for material selection, slider momentum and pull to refresh. The [defaults checker](../scripts/check-control-defaults.py) compares the marked Web blocks with Rust. Change the Rust literals first, run `python3 scripts/check-control-defaults.py --write` and review the diff. Each host still owns event delivery and cancellation.

| Behavior | How to use it | What the replay found |
| --- | --- | --- |
| [Adaptive material](../evidence/verification/material-history/README.md) | Call `GlassAdaptiveMaterial::Enabled.apply(cx)` or `setAdaptiveMaterial(true)`. Keep one history per plate. | The initial threshold is 0.101. Dark plates switch at 0.103 and light plates switch below 0.099. A lifted lens now falls back to the host immediately when its source disappears. |
| [Slider momentum](../evidence/verification/slider-projection/README.md) | Opt into `.touch_momentum(true)` or use Web `touchMomentum: {sampling:"delivered", response:350}` with `touchThreshold:10` for compact pickup. | All 15 strokes landed within 0.001 pt across Rust and three browsers. A stale timestamp after a hold previously added 13.86 pt of travel. |
| [Elastic refresh](../evidence/verification/refresh-desktop/README.md) | Use `GlassRefreshable::elastic` or pass `response:"elastic"` to `mountRefreshable`. Move the rows by the supplied offset and keep the viewport fixed. | All 68 pulls matched the reference decision. Elastic mode fires once at threshold crossing. The default release mode lets a retreat disarm the request. |

From a prepared checkout with Rust, the site dependencies and Playwright browsers, run the following checks. Each Node replay also accepts the extracted Web module directory as its first argument.

```sh
python3 scripts/check-control-defaults.py
node site/scripts/test-material-history.mjs
node scripts/check-slider-projection.mjs
node scripts/check-refresh-desktop.mjs
```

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

The [desktop example](../crates/glassloom/examples/intrinsic_grid.rs) and [Metal probe](../src/grid_study.rs) now share one [scene](../crates/glassloom/examples/intrinsic_grid/scene.rs). On Mac, run `cargo run --locked -p glassloom --example intrinsic_grid` and press Space to cycle through 36 layouts. Append `-- --focus-study` to edit two fields and use F2 to change the profile without replacing the editor.

The [headless inspector](agent-protocol.md#register-your-own-app) includes `grid-core.wasm` in its build snapshot. Registered apps can load it through the same versioned package. Run `node --test --test-name-pattern="registered apps" site/scripts/test-inspection.mjs` to check both cell positions without a server.

## Audit on December 29, 2026

Run `python3 scripts/audit_interactions.py --json` to inspect the 134 catalog entries. The static plan names 123 directed simulator targets. The other 11 include desktop windows, commands and split views. The report lists direct helper calls in production source. A wrapper can use a helper indirectly. Use [progress.py](../scripts/progress.py) for actual verification counts.

On macOS 27.3.1, [the spring check](../scripts/check-springs) sampled 2,480 SwiftUI values and velocities. Maximum position error was below 0.000001 pt for Rust and Web. The Rust and Web button responses agreed within 0.000001 pt over 12,208 samples. Against recorded native button runs, mean width errors ranged from 0.536 to 1.554 pt. The holdout retap set matched 32 of 36 growth decisions above 1 pt. These measurements cannot establish display latency.

### Remaining differences

- **Material samples** must be opaque for a direct comparison. Rust rejects an invalid set. Web skips nonopaque points if usable samples remain.
- **Slider timing** defaults to 350 ms for the desktop fast response and 360 ms for delivered Web input. One recorded iPhone stroke still exceeds the early travel limit.
- **Refresh insets** remain host-controlled. Against 1,261 SwiftUI return frames the mean position error was 1.098 pt and the maximum was 24.452 pt during a sequence with a changing loading inset.
- **Input and display** still need separate evidence for physical touch, speech and frame presentation. The touch profile currently covers five desktop control paths.
