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

## Keep the shared controls small

The [usage audit](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/control-usage/README.md) traces direct imports and Rust mappings separately. Prioritize surfaces, buttons, switches, sliders, pickers and the navigation and editing flows that use them. Before adding a public control, try the interaction with an existing role and shared motion. A new input model, focus contract or accessibility action can justify a separate primitive. Keep page-specific policy, fields and shortcuts in the app.

For a small Web app, [load just the controls in use](../ports/web/README.md#load-only-the-controls-a-page-uses). Library and its settings dialog have explicit modules. For desktop, use the same GPUI controls across all three hosts. Keep shape variants, toolbar items and command groups as operations on shared types.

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

Touch selects 44 pt list and table rows, enlarged navigation link targets, touch feedback on tab drags, grip pickup for continuous touch sliders and [longer fades under pinned bars](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/safe-area/visibility/README.md). Override a single bar with `.presentation(GlassControlPresentation::Desktop)`. Keep dense areas with `.row_size(GlassRowSize::Desktop)`. Use `.touch_target(false)`, `.tab_motion(GlassTabMotion::Automatic)` or `.touch_pickup(false)` for individual exceptions. Tab placement, momentum, keyboard navigation and adaptive contrast remain independent. See the [runtime example](../crates/glassloom/examples/control_presentation.rs) and [live Mac results](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/control-presentation/README.md).

## Shared control defaults

Rust defines 21 shared values for material selection, slider momentum and pull to refresh. The [defaults checker](../scripts/check-control-defaults.py) compares the marked Web blocks with Rust. Change the Rust literals first, run `python3 scripts/check-control-defaults.py --write` and review the diff. Each host still owns event delivery and cancellation.

| Behavior | How to use it | What the replay found |
| --- | --- | --- |
| [Adaptive material](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/material-history/README.md) | Call `GlassAdaptiveMaterial::Enabled.apply(cx)` or `setAdaptiveMaterial(true)`. Keep one history per plate. | One translucent sample restores the host appearance and clears only that plate’s history. The next complete set starts at 0.101. Dark plates switch at 0.103 and light plates switch below 0.099. |
| [Slider momentum](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/slider-response/README.md) | On a continuous slider use `.touch_pickup(true).touch_momentum(true)` or pass `{touchThreshold: "delivered", touchMomentum: {sampling: "delivered"}}` to `mountTouchSlider`. | Both use a 350 ms fast response, 90% of release speed on slow returns and a 450 ms commit deadline. Rust and three browsers agreed within 0.001 pt at all six sample times on 15 strokes with compact pickup. |
| [Elastic refresh](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/refresh-desktop/loading/README.md) | Use `GlassRefreshable::elastic` or pass `response: "elastic"` to `mountRefreshable`. Keep the viewport fixed and translate the rows by the supplied offset. | Elastic mode fires once at threshold crossing and eases resistance as the finger continues downward. All 68 decisions matched the reference. The default release mode lets a retreat disarm the request. |

These checks use synthetic browser input and recorded XCTest drags from the iOS and iPadOS 27.3 simulators. Install Rust, the site dependencies and Playwright browsers first. Each Node replay also accepts an extracted Web module directory as its first argument. The slider response report includes failing observations in its JSON output.

```sh
python3 scripts/check-control-defaults.py
node site/scripts/test-material-history.mjs
node site/scripts/test-material-samples.mjs
node scripts/check-slider-projection.mjs
python3 scripts/compare-slider-scrubbing.py --check
python3 scripts/compare-slider-response.py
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

Use `.baseline(guide, child)` in place of `.cell(child)` when the first baseline is known. The guide is a distance from the top. Use `.direction(GlassLayoutDirection::RightToLeft)` for a mirrored grid. Keep logical row order unchanged. [See measured output and limitations](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/verification/grid/shared/README.md).

The [desktop example](../crates/glassloom/examples/intrinsic_grid.rs) and [Metal probe](../src/grid_study.rs) now share one [scene](../crates/glassloom/examples/intrinsic_grid/scene.rs). On Mac, run `cargo run --locked -p glassloom --example intrinsic_grid` and press Space to cycle through 36 layouts. Append `-- --focus-study` to edit two fields and use F2 to change the profile without replacing the editor.

The [headless inspector](agent-protocol.md#register-your-own-app) includes `grid-core.wasm` in its build snapshot. Registered apps can load it through the same versioned package. Run `node --test --test-name-pattern="registered apps" site/scripts/test-inspection.mjs` to check both cell positions without a server.

## Audit on December 29, 2026

Run `python3 scripts/audit_interactions.py --json` to inspect the 134 verification roles behind the [0.3 catalog](controls.md). The static plan names 123 directed simulator targets. The other 11 include desktop windows, commands and split views. The report lists direct helper calls in production source. A wrapper can use a helper indirectly. Use [progress.py](../scripts/progress.py) for actual verification counts.

On macOS 27.3.1, [the spring check](../scripts/check-springs) sampled 2,480 SwiftUI values and velocities. Maximum position error was below 0.000001 pt for Rust and Web. The Rust and Web button responses agreed within 0.000001 pt over 12,208 samples. Against recorded native button runs, mean width errors ranged from 0.536 to 1.554 pt. The holdout retap set matched 32 of 36 growth decisions above 1 pt. These measurements cannot establish display latency.

### Remaining differences

- **Material samples** can miss a small transparent detail between points. The Web sampler read unchanged, fully transparent keyed artwork once in 120 draws. This measures canvas reads only.
- **Slider timing** passed the 64-stroke check, including the iPhone Dark stroke at 2.098 pt against a 2.1 pt limit. In the wider replay, all 144 landings were within 0.5 pt of SwiftUI. One iPad Light poll after a gap in display callbacks still missed by 13.925 pt. The faster Web default improved agreement with binding writes but increased mean fast callback error from 0.289 to 0.373 pt.
- **Refresh insets** remain host-controlled. Glassloom smooths the abrupt change seen in SwiftUI during loading. Across 1,261 recorded return frames the mean error was 0.836 pt and the maximum was 12.518 pt. The same recordings informed the curve. Fresh simulator pulls and live GPUI dispatch remain open.
- **Input and display** still need separate evidence for physical touch, speech and frame presentation. The touch profile currently covers six desktop control paths.
