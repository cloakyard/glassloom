# Glassloom

**Liquid Glass surfaces and controls for native Rust apps built with GPUI.**

[Get started](#getting-started) · [Documentation](https://glassloom.cloakyard.com/docs/) · [Integration guide](docs/integration.md) · [Showcase](https://glassloom.cloakyard.com/) · [0.1.0 developer preview](release/0.1.0) · [Rust API](https://docs.rs/glassloom/0.1.0/glassloom/) · [GPUI upstream](https://github.com/zed-industries/gpui) · [Cloakyard](https://cloakyard.com/) · [Support](https://ko-fi.com/sumitsahoo21)

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-yellow.svg" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/renderer-macOS%20Metal-blue" alt="Verified renderer on macOS Metal">
  <img src="https://img.shields.io/badge/release-developer%20preview-555" alt="Developer preview">
</p>

<p align="center">
  <img src="evidence/comparison.png" alt="Matched native window crops showing GPUI and SwiftUI rendering Clear, Regular, and the custom Frosted composition over the same chart" width="860">
</p>

## Overview

<!-- progress:start -->
**[SwiftUI component parity](docs/components.md)** · 0 of 134 verified on all 4 platforms. 134 partial and 0 planned.

536 of 536 component–platform pairs still need verification (100.0% pending). 536 have evidence (100.0%), including 536 partial and 0 verified comparisons.

**1.0 must-haves** · 0 of 45 components verified on all 4 platforms. 180/180 pairs have evidence (100.0%). 180 pairs still need verification.

[8 of 34 release checks remain open](docs/roadmap.md#release-milestones). These checks cover different amounts of work and overlap with component testing.
<!-- progress:end -->

Glassloom is an open-source UI library by Cloakyard. Its controls refract the content behind them as you scroll, drag and change selections. I compare them with native SwiftUI controls on the same backdrops.

The macOS preview uses Metal. An experimental Linux port runs the same surface API in Wayland and X11 windows using wgpu. Windows defaults to an opaque fill. The [experimental D3D11 pass](docs/integration.md#try-windows-d3d11) has passed native Windows software-rendered comparisons against SwiftUI. [Research and measurements](docs/research.md) · [Phased roadmap](docs/roadmap.md)

The [Web prototype](ports/web/README.md) uses the portable WGSL shader with an app-supplied backdrop and native HTML controls. Try [Writing Desk](site/src/pages/showcase/studio.astro), [Glass shapes](site/src/pages/showcase/shapes.astro), [Field Notes](site/src/pages/showcase/notebook.astro), [Dispatch](site/src/pages/showcase/dispatch.astro), [Lightbox](site/src/pages/showcase/lightbox.astro), [Postcard](site/src/pages/showcase/postcard.astro), [Folio](site/src/pages/showcase/folio.astro), [Quill](site/src/pages/showcase/quill.astro), [Daybreak](site/src/pages/showcase/daybreak.astro), [paths and nested corners](site/src/pages/showcase/paths.astro), [background materials](site/src/pages/showcase/materials.astro), the [tint studio](site/src/pages/showcase/palette.astro), the [folder browser](site/src/pages/showcase/folders.astro), [images and gradients](site/src/pages/showcase/drawing.astro), [glass layout and shapes](site/src/pages/showcase/layout.astro), [Glass in motion](site/src/pages/showcase/layers.astro), [Photo navigation](site/src/pages/showcase/navigation.astro), [Place Library with shared settings](site/src/pages/showcase/library.astro) and [notification controls](site/src/pages/showcase/web.astro) or [build the standalone volume slider](ports/web/README.md#build-a-standalone-app). The shared surface uses WebGPU, tries WebGL 2 when the API or adapters are unavailable and keeps controls usable on an opaque surface if rendering fails. Web is an experimental [roadmap target](docs/roadmap.md#web) outside the published desktop crate.

## Features

- Open a searchable list and detail view in independent windows with `GlassWindowGroup`. On Windows, assistive clients can edit the search, select a row and invoke review or removal. [Integration example](docs/integration.md#open-a-searchable-library-window) · [Row commands and confirmation](docs/integration.md#act-on-a-library-row) · [SwiftUI, Linux and Windows comparisons](docs/research.md#searchable-library-windows) · [Windows assistive controls](docs/research.md#windows-assistive-controls)
- Share app preferences across windows with `GlassSettingsWindow`. The library example adjusts toolbar glass strength, label size and previews while keeping each window’s search independent. [Integration](docs/integration.md#share-a-settings-window) · [SwiftUI comparison](docs/research.md#the-settings-window)
- Use [`GlassToolbarGroup`](docs/integration.md#group-two-toolbar-buttons) for a row or column of circular buttons with one shared backdrop. Each button keeps its own action and focus. Use `.capsule(px(36.))` for a continuous toolbar background and `.toolbar_highlight(true)` for press and recoil. [Measured outline](docs/research.md#shared-toolbar-capsule) · [Measured press and recoil](docs/research.md#toolbar-press-and-recoil) · [SwiftUI comparison](docs/research.md#shared-toolbar-buttons) · [Eight-button accessibility check](evidence/interaction/toolbar-group/ax.json)
- Use the lower-level surface for three circles with different diameters and independent gaps. [Overlapping buttons](docs/integration.md#set-each-gap-independently) keep their own actions. All 15 click and drag paths matched SwiftUI on macOS. [Toolbar example](crates/glassloom/examples/toolbar.rs) · [Quarter-speed comparison](evidence/interaction/group-motion/retarget/light.mp4) · [Rim comparison](evidence/interaction/rim/light.png) · [Scrolling comparison](evidence/interaction/refraction/scroll/dark.mp4) · [Refraction study](docs/research.md#refraction-under-moving-content)
- Present a `GlassSheet` for confirmation. Tab stays between the two actions. Use `GlassSheet::review` to open a second sheet. If controls disappear, [focus skips to the next surviving button](docs/research.md#focus-after-multiple-removals). [Sheet guide](docs/integration.md#present-a-confirmation-sheet) · [Standard and glass comparison](evidence/interaction/sheet/light.png) · [Half-speed focus replay](evidence/interaction/sheet/motion/light.mp4) · [Interrupted dismissal](docs/research.md#interrupted-sheet-presentation) · [Nested sheets](docs/integration.md#nest-a-confirmation-inside-a-review-sheet) · [Nested motion](evidence/interaction/sheet/nested/motion/light.mp4) · [Early Escape and reopening](docs/research.md#interrupted-nested-sheets)
- Open a `GlassMenu` with a click or Space. Arrow keys skip disabled commands. Drag between rows to choose a command on release. [Menu guide](docs/integration.md#add-a-glass-menu) · [SwiftUI comparison](evidence/interaction/menu/light.png)
- Use [`GlassButton::toggle`](docs/integration.md#add-a-toggle-button) to keep a selected setting highlighted. A mixed group turns on with one click.
- Use [`GlassCheckbox`](docs/integration.md#add-a-checkbox) for one option or a group. A dash means only some items are checked. Click it to select the entire group.
- [Draw shapes](docs/integration.md#draw-shapes) with fills, inside borders and pointer tests. Choose continuous glass corners or circular ends. [Rust example](crates/glassloom/examples/shapes.rs)
- [Build a sortable table](docs/integration.md#build-a-table) with nested rows, resizable columns and stable selection. [Rust example](crates/glassloom/examples/table.rs) · [Desktop comparison](docs/research.md#table-selection-and-column-resizing)
- [Build a sidebar](docs/integration.md#build-a-sidebar) with sections, nested folders and unread counts. Selection follows the folder when favorites move. [Rust example](crates/glassloom/examples/sidebar.rs)
- [Adjust the glass over a scrolling palette](crates/glassloom/examples/scroll_bars/scene.rs) on the development branch. Pick a sample, open Details and resize the inspector. [Pinned controls](docs/integration.md#pin-controls-and-show-an-inspector)
- [Browse 1,250 swatches](crates/glassloom/examples/collections.rs) with a virtualized grid. Jump to the selected color or move with the arrow keys. [Collection guide](docs/integration.md#scroll-through-a-collection)
- [Edit a name and a masked value](docs/integration.md#edit-single-line-fields) with keyboard selection, clipboard shortcuts and Return. Masking is a preview without OS secure entry.
- [Search a collection](docs/integration.md#search-a-collection) with keyboard suggestions, filters and an empty state. [Rust example](crates/glassloom/examples/search.rs)
- [Keep your place across tabs](docs/integration.md#navigate-between-views) with a typed path, glass links and a collapsible sidebar. [Rust example](crates/glassloom/examples/navigation.rs)
- [Build a settings form](docs/integration.md#build-a-settings-form) with aligned labels, nested boxes and a working switch. [Rust example](crates/glassloom/examples/forms.rs)
- [Lay out a glass panel](docs/integration.md#lay-out-a-glass-panel) with `GlassStack` rows, columns, spacers and dividers. Use `GlassLayers` to place controls above a surface. [Preferences example](crates/glassloom/examples/stacks.rs) · [SwiftUI comparison](docs/research.md#stack-spacing-and-layer-order)
- Use `GlassSwitch` for an on/off setting. The thumb lifts into glass, [stretches through quick turns](docs/research.md#switch-stretch-through-a-turn) and [settles on release](docs/research.md#switch-release-and-final-pixels). On Linux, a temporary fill keeps the thumb moving while the [lens shader](docs/research.md#faster-switch-refraction-on-software-vulkan) loads. [Compare interrupted drags with SwiftUI](docs/research.md#switch-release-and-interruption). [Switch guide](docs/integration.md#add-a-glass-switch) · [Half-speed replay](evidence/interaction/switch/light.mp4) · [Rapid turns and Reduce Motion](docs/research.md#switch-reversals-and-reduce-motion) · [SwiftUI comparison](docs/research.md#desktop-glass-switch)
- Select Clear, Regular or Frosted with the desktop segmented picker. Drag across choices to preview them, release to select, or use the arrow keys and Space. In the Mac fixture the selected face measured 53 pt throughout the drag in both GPUI and SwiftUI. [Picker guide](docs/integration.md#add-a-segmented-picker) · [Native comparison](docs/research.md#desktop-segmented-picker)
- Use [`GlassLink` and `GlassLabel`](docs/integration.md#add-links-and-labels) to open a destination or present a name with an optional icon. Links can route within your app.
- Use `GlassButton` for desktop actions. [Choose a bordered or plain style and bind Return](docs/integration.md#choose-a-default-action) within a dialog. Add [`.prominent(true)`](docs/integration.md#emphasize-an-action) to emphasize the primary action. It handles [rounded corners, drag-out and re-entry](docs/research.md#button-corners-and-drag-tracking), supports [keyboard focus after a click](docs/research.md#button-focus-after-a-click) and accessibility activation, and accepts your app's glass strength. Choose one of [five sizes](docs/research.md#glass-button-sizes) with `.control_size(GlassButtonSize::Regular)`. The default is Large. [Disabled text](docs/research.md#disabled-labels-and-button-rims) follows the color of the glass. Compare [edge refraction](docs/research.md#button-refraction-over-photographs-and-lines), [scrolling](docs/research.md#continuous-scrolling-behind-a-button), [high-contrast photos](docs/research.md#contrast-across-a-button-and-redraw-timing), [drag and wheel timing](docs/research.md#drag-and-wheel-events-behind-a-button) and [moving stripes at 60 and 120 Hz requests](docs/research.md#moving-grayscale-stripes-and-display-cadence). [Button guide](docs/integration.md#add-a-glass-button) · [Button availability](docs/research.md#disabling-and-removing-a-focused-button) · [Focus after removing several buttons](docs/research.md#focus-after-removing-several-buttons) · [Native comparison](docs/research.md#desktop-glass-button)
- Follow macOS Increase Contrast automatically on Metal, including in an idle window. Clear’s mean interior error against SwiftUI on held-out tonal steps fell from 99.18 to 3.50 out of 255. [Measured contrast response](docs/research.md#live-metal-contrast)
- Show a moving bar or spinner with `GlassProgressView::indeterminate`, switch to a fraction when the total arrives and use `GlassGauge` for capacity. Use [a timer](docs/integration.md#show-a-timer) to fill or count down over an interval. The [download example](docs/integration.md#show-progress-and-capacity) combines a bar, a capacity ring and a Stepper on adjustable glass.
- Share one [`GlassValueRange`](docs/integration.md#link-a-slider-stepper-and-gauge) across a slider, stepper and gauge. Its normalized value can drive the same glass material on several surfaces in the development checkout.
- Use [`GlassStepper`](docs/integration.md#add-a-stepper) to adjust a quantity. Hold either arrow to repeat, drag away to stop or use the keyboard.
- Use `GlassSlider` for continuous or stepped values. Its thumb lifts into glass, stretches during a drag and gently recoils when you stop. On macOS, opt into `.smooth_tracking(true)` for continuous drags. [Watch the SwiftUI comparison](evidence/interaction/slider/travel/light.mp4). [Slider guide](docs/integration.md#add-a-glass-slider) · [Runnable example](crates/glassloom/examples/slider.rs) · [SwiftUI comparison](docs/research.md#desktop-glass-slider)
- Follow window focus on Metal and Linux wgpu. On macOS, switching apps and focusing another window produced identical inactive capsule pixels within each renderer for all three presets. [Window-focus comparisons](docs/research.md#window-activation) · [App-switch study](docs/research.md#switching-to-another-app)
- Follow the window's light or dark appearance on Metal and Linux wgpu. On held-out Dark Aqua tonal steps, the calibrated Metal material scored 3.59/255 for Regular and 3.26/255 for Frosted against SwiftUI. [Dark comparisons and measurements](docs/research.md#dark-aqua-calibration)

- Add `GlassSurface` behind existing GPUI content. Choose Clear, Regular, Frosted or any strength in between. On macOS, Reduce Transparency switches idle windows to a solid fill. The optional [tint curve](docs/integration.md#give-users-an-appearance-setting) uses measurements from five SwiftUI Regular settings in each appearance.
- Keep toolbar symbols sharp while text and photographs scroll behind them. [Live text replay](evidence/interaction/live-text/dark.mp4) · [Photo replay](evidence/interaction/content/photo/light.mp4) · [Overlapping groups](docs/research.md#live-type-and-layered-glass) · [Fine lines through two layers](docs/research.md#fine-lines-through-two-layers)
- Switch between custom Metal, native SwiftUI and native AppKit in the same window. Move the backdrop to inspect live refraction while the label stays sharp.
- In the development checkout, [tune a shared glass profile](docs/integration.md#calibrate-a-shared-glass-profile) against recorded SwiftUI references. Try the same changes on live controls and save the profile for the native or Linux comparison.
- Rerun the image and geometry checks for each material change. On the original chart the mean interior RGB error against SwiftUI was **5.00/255 for Clear and 6.10/255 for Regular**. On tonal steps, [Clear rim error](docs/research.md#clear-rim-calibration) fell from 31.10 to 7.99/255. [Native evidence](evidence/macos)
- Render live glass on Linux. The window tests compare Wayland and X11 pixels at 1× and 2× against each other and against SwiftUI fixtures. The measured adapter is Mesa software Vulkan. [Linux window comparisons](evidence/linux/windows/native-comparison.png) · [Measurements](evidence/linux/windows/results.json)
- Switch between light and dark and drag through 21 real GPUI captures per appearance in the Astro showcase. Compare Clear and Regular against the corresponding SwiftUI styles and Frosted against our thick-material SwiftUI composition. [Showcase source](site)

## Privacy

The Rust material samples its own window on the GPU. The native comparison tool captures the fixture window to disk when run in capture mode. The static showcase serves recorded images and has no analytics or uploads.

## Getting started

Add the Glassloom 0.1.0 developer preview to your Rust app from crates.io.

```sh
cargo add glassloom@0.1.0
```

Import the controls and their renderer with `use glassloom::{GlassSlider, gpui};`. Cargo selects Metal on macOS and wgpu on Linux. On Windows, add `--features windows-glass` for D3D11 refraction.

Build a [first app](docs/integration.md#start-a-standalone-app) with the [standalone slider](release/0.1.0/slider.rs), or [add Glassloom to an existing window](docs/integration.md#install-into-an-existing-app). [Platform prerequisites](docs/integration.md#platform-support) · [0.1 API compatibility](docs/integration.md#api-compatibility) · [Release status](docs/roadmap.md#cratesio-release)

## Development

After cloning or updating the repository, run `scripts/prepare` for macOS or Windows and `scripts/prepare-linux` for Linux before building with `--locked`. Both commands also update an existing prepared tree. The [standalone GPUI 0.3 probe](docs/research.md#standalone-gpui-03) explains why Glassloom still supplies patched GPUI sources.

Run `cargo run --locked -p glassloom-probe` for the interactive lab. On macOS 26 or later, compare both styles against real SwiftUI. [Measurement instructions](docs/integration.md#compare-a-change-against-swiftui)

The development port, standalone installer and package now share [one wgpu 31.0.1 patch](patches/zed-linux-wgpu31.patch). Shader validation uses the matching Naga release. To compare bounded and full backdrop copies on a Vulkan device, run `cargo run --locked --manifest-path ports/linux/Cargo.toml --example backdrop_regions`. Check that every entry in `checks` and `ordinary_checks` reports zero `different_channels` and a positive `changed_images` count.

On macOS and Windows, `glassloom::gpui::http_client` now exposes `gpui_http_client` 0.3.0. If your app implements `HttpClient`, remove the old `type_name` method. Import `anyhow::Result` directly if you previously used the HTTP module’s `Result` re-export. Applications that use the default client need no changes.

### Windows touchscreen example

To try direct touch in a standalone slider, open Git Bash at the root of a development checkout with Python 3, the MSVC Rust toolchain and the Windows SDK installed. Choose a new output directory.

```sh
python scripts/install --platform windows "../Glassloom Starter"
cd "../Glassloom Starter"
cargo run
```

Close the window and run `cargo run --features windows-glass` to try D3D11 refraction. Both builds use the same input path. The app carries its own copy of Glassloom and the pinned GPUI renderer. To install just the path dependency, use `python scripts/install --platform windows --library-only ../glassloom-local` from the checkout.

### Showcase

Run the showcase from this checkout with Node.js 22.23.4 or newer and npm. The site uses the same capture files as the native verifier.

```sh
npm --prefix site ci
npm --prefix site run dev
```

## Design and assets

Glassloom’s [layered glass mark](artwork/Glassloom.icon) and [social preview](site/public/og.png) follow Cloakyard Air 1.8.13. The illustrated contour map introduces refraction. The comparison below it uses recorded GPUI and SwiftUI windows. Open `/showcase/` for four paired motion studies or `/showcase/studies/` for the full test recordings. The site build verifies the pinned family stylesheet, contract and marks. [Showcase design and browser checks](site/DESIGN.md)

## Project structure

| Path | Contents |
| --- | --- |
| [ports/linux](ports/linux) | Linux wgpu integration, interactive fixture and compositor capture tools |
| [crates/glassloom](crates/glassloom) | Rust surface API and consuming example |
| [src](src) and [reference](reference) | GPUI fixture, SwiftUI and AppKit implementations |
| [patches](patches) and [shaders](shaders) | Pinned GPUI Metal changes and portable WGSL |
| [scripts](scripts) and [evidence](evidence) | Preparation, measurement tools, captures and scores |
| [site](site) | Astro showcase and developer guide |
| [.agents/skills](.agents/skills) | Repository-local agent skill for building and checking glass |
| [docs](docs) | Integration, research and phase gates |

## Deployment and releases

The [0.1.0 release notes](release/0.1.0/README.md) include the standalone example, platform coverage and checksums for the [published crate](https://crates.io/crates/glassloom/0.1.0). Build the static showcase with `npm --prefix site run build`, then serve `site/dist/`. The roadmap defines the Windows, Linux, accessibility and performance gates for a public framework release. [Roadmap](docs/roadmap.md)

## Contributing

Ongoing work lands on [`dev`](https://github.com/cloakyard/glassloom/tree/dev). Target contributions there. When a [release milestone](docs/roadmap.md#release-milestones) passes its checks, open a pull request from `dev` into `main` with the measurements and remaining gaps.

Start from the matching native SwiftUI component or fixture. Include the change in visual metrics, foreground behavior and tested OS, and keep each phase independently reproducible. Agents working in the checkout can use `$build-glassloom`. [Contributor skill](.agents/skills/build-glassloom/SKILL.md)

## License

Original project code is available under the [MIT license](LICENSE). The modified upstream GPUI sources retain Apache-2.0. [Third-party notices](THIRD_PARTY.md)
