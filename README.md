<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="site/public/brand/glassloom-dark-108.png">
    <img src="site/public/brand/glassloom-108.png" width="72" height="72" alt="">
  </picture>
</p>

<h1 align="center">Glassloom</h1>

<p align="center">Liquid Glass controls for Rust and the Web</p>

<p align="center">
  <a href="#getting-started">Get started</a> · <a href="docs/aperture.md">Run Aperture</a> · <a href="https://glassloom.cloakyard.com/">Website</a> · <a href="CHANGELOG.md">Changelog</a> · <a href="https://ko-fi.com/sumitsahoo21">Support</a>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-yellow.svg" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/platform-macOS%20%7C%20Windows%20%7C%20Linux%20%7C%20Web-blue" alt="macOS, Windows, Linux and Web">
  <a href="https://crates.io/crates/glassloom"><img src="https://img.shields.io/crates/v/glassloom.svg" alt="Latest Glassloom release on crates.io"></a>
</p>

<p align="center">
  <a href="docs/aperture.md">
    <img src="artwork/aperture-web.webp" width="1024" alt="Aperture on the Web. A circular Clear lens bends the breaking surf in Whitewater. Glass controls select the scene, material and shape.">
  </a>
</p>

[Run Aperture](docs/aperture.md) on macOS, Windows, Linux or the Web. Drag the lens across the surf. Switch from **Clear** to **Regular** to **Frosted** and watch the foam soften inside the circle.

## Overview

Glassloom is a Rust UI library for GPUI. A glass surface samples the content behind it as you scroll or drag. Lines bend at the rim, the backdrop softens, and the text and controls above it stay sharp.

**0.3.0 is the current development build.** [Try it from source](docs/integration.md#try-glassloom-03) for adaptive label contrast, field styling, touch menus, adjustable tab motion and [slider pickup and momentum](docs/integration.md#add-a-glass-slider). The [development Web package](docs/integration.md#get-the-development-web-package) includes [Coastline’s expanding Search](docs/integration.md#expand-search-from-the-tab-bar), Field Notes and a [React 19 starter](ports/web/README.md#try-the-react-editor).

[Browse the controls](docs/controls.md) · [Compare materials](https://glassloom.cloakyard.com/#compare) · [Read the integration guide](docs/integration.md)

The [top priority for 0.3](docs/roadmap.md#interaction-convergence-for-03) is consistent movement and feedback across touch, pen, mouse and keyboard.

### How close is it to macOS Liquid Glass?

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="artwork/film/comparison-dark.webp">
  <img src="artwork/film/comparison-light.webp" alt="Regular glass over the same contour map. Glassloom on the left, SwiftUI on the right." width="800" height="450">
</picture>

I compare Glassloom with native SwiftUI over the same backdrop. On a 248 × 76 pt capsule captured at 2× on macOS 27.2.1, the largest visible differences are near the rim. Follow the orange line as it crosses the top edge.

| Light contour chart | Interior error | Outer 2 pt before tuning | Outer 2 pt after tuning |
| --- | ---: | ---: | ---: |
| [Clear](docs/research.md#clear-rim-calibration) | 5.00 | 22.44 | 16.37 |
| [Regular](docs/research.md#regular-capsule-calibration) | 6.37 | 20.60 | 16.02 |

Each number is the mean absolute difference per RGB channel out of 255. Lower is closer to SwiftUI. The interior excludes the foreground label and rim. Frosted is a custom composition.

These Mac captures predate the latest [Regular rim adjustment](docs/research.md#regular-capsule-shoulders). On `dev`, mean rim error across six WebGPU scenes fell from 12.76 to 8.67. The measured interior stayed identical.

[Tune the same capsule in a browser](ports/web/README.md#tune-a-shared-glass-profile). Compare the pixels from WebGPU or WebGL 2 with SwiftUI, isolate the rim and take both appearance profiles into a Rust app.

### What does a glass toolbar cost?

In a [Metal test on an M2 Max running macOS 27.3.1](docs/research.md#metal-frame-times), moving a photograph behind 24 buttons took **19% less GPU time at p95** when each row of eight shared one surface. Each button kept its own action and hit area. Sharing changes how the glass blends at the edges.

| 4K drawable, 120 Hz requested | GPU time at p95 | Update to screen at p95 |
| --- | ---: | ---: |
| 24 individual surfaces | 2.67 ms | 40.37 ms |
| 3 shared rows | 2.15 ms | 37.44 ms |

The two layouts delivered 120 and 119 distinct updates per second respectively. Both missed the 8.33 ms update-to-screen target. Each ran once on the built-in display, which clipped the outer edges of the 4K window. [See all 32 measurements](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/performance/metal/27.3.1/results.json) · [Build a shared toolbar](crates/glassloom/README.md#give-three-buttons-one-surface)

On the Web, [reuse the backdrop](ports/web/README.md#reuse-an-unchanged-backdrop) while a lens moves. In a [Chromium software GPU replay](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/web/consumer.json), eight 4 px moves took **4 WebGPU filter passes instead of 32**. WebGPU and WebGL 2 each reused the lower panel from the first drag and matched a full repaint pixel for pixel. [Try the moving lens](https://glassloom.cloakyard.com/showcase/interaction/).

### Platform support

| Platform | Rendering | What has been checked |
| --- | --- | --- |
| [macOS](docs/integration.md#prepare-the-macos-metal-preview) | Metal | Live windows, matched SwiftUI captures, motion and input |
| [Windows](docs/integration.md#try-windows-d3d11) | Opaque by default, opt in to D3D11 with `windows-glass` | [Windows 11 ARM64 in UTM](https://github.com/cloakyard/glassloom/blob/5e0c9739a941681ceee352230e41d85c1343ca48/evidence/windows/arm64/README.md), VirtIO and WARP, keyboard, touch injection and UI Automation |
| [Linux](docs/integration.md#use-the-linux-wgpu-port) | Experimental wgpu on X11 and Wayland | [Ubuntu ARM64 in UTM](docs/integration.md#ubuntu-arm64-in-utm), Mesa software Vulkan, client scaling and AT-SPI |
| [Web](ports/web/README.md) | Separate experimental browser module with WebGPU, WebGL 2 and opaque fallback | App-supplied backdrops, HTML controls and browser input |

Physical GPU, touchscreen and assistive technology coverage varies by platform. [Current checks and gaps](docs/roadmap.md#platform-evidence)

## Features

- **Tune glass once.** Set a shared [appearance profile](docs/integration.md#calibrate-a-shared-glass-profile) for controls, or put a `GlassSurface` behind your own content. Move continuously from Clear through Regular to Frosted.
- **Build a window.** Combine [adaptive toolbars](docs/integration.md#adapt-a-toolbar-to-available-width), navigation, menus, settings and confirmation sheets. Preserve actions and focus as space changes.
- **Work with data.** [Tables](docs/integration.md#build-a-table) support sorting, selection, column moves, exact widths and saved layouts. Try the [Music Library](https://glassloom.cloakyard.com/showcase/table/) in your browser.
- **Support different inputs.** Use keyboard navigation, [touch targets](docs/integration.md#size-controls-for-touch) and platform accessibility bridges. [Touch coverage](docs/roadmap.md#touch-support-across-platforms)

## Privacy

The renderer samples content in the app’s own window. Capture tools save fixture images locally when you run them. The showcase uses recorded comparisons and runs browser demos on your device. [Privacy details](https://glassloom.cloakyard.com/privacy/)

## Getting started

### Run 0.3 from this checkout

[Inspect an interaction from your terminal](docs/agent-inspection.md) with JSON state and PNGs. Use headless Chromium for Web examples or a hidden Metal window on macOS. Run [the full Mac suite](docs/agent-inspection.md#run-a-native-suite) with up to four workers. It covers sliders, switches, buttons, checkboxes, segmented pickers, both tab layouts and scrolling behind glass.

The 0.3.0 workspace, source installer and registry candidate use GPUI 0.3.0 on macOS, Windows and Linux. Use `glassloom::gpui_platform::application()` to start the same app on all three. On Mac, install the [Metal shader translator](docs/integration.md#macos-setup) first. Check the [macOS](docs/integration.md#macos-03), [Windows](docs/integration.md#windows-03) or [Linux](docs/integration.md#linux-03) setup. Run from the repository root. Use `python` in Git Bash on Windows.

```sh
python3 scripts/install --starter aperture ../aperture
cd ../aperture
cargo run
```

Drag the lens across the surf in [Aperture](docs/aperture.md). Press **M** to change the material and **S** to change the shape. Windows starts opaque. Close the app and run `cargo run --locked --features windows-glass` to try D3D11.

[Choose from 14 desktop starters](docs/integration.md#choose-a-desktop-starter), including Estuary, Glass Studio, Library, Fieldwork and Lightbox, or [add the library to your app](docs/integration.md#integrate-03-into-a-rust-app). To [build all 14 and keep the executables](docs/integration.md#build-and-export-all-starters), run `python3 scripts/check-starters --export-bins ../glassloom-apps` from the checkout. Choose a new output directory. The check builds for your host without opening windows.

For **Web or React 19**, [download or build the npm candidate](docs/integration.md#install-glassloom-web-with-npm). Put the archive beside your app’s `package.json` and run a temporary install.

```sh
npm install --no-save ./cloakyard-glassloom-0.3.0.tgz
```

Once 0.3.0 is published, install it by name.

```sh
npm install @cloakyard/glassloom
```

To try the standalone demos from this checkout, use Node.js LTS. The browser build is independent of the desktop app.

```sh
node ports/web/build.mjs ../glassloom-web
python3 -m http.server 8080 --bind 127.0.0.1 --directory ../glassloom-web
```

Open [Coastline](http://127.0.0.1:8080/explore.html), try [Field Notes](http://127.0.0.1:8080/editor.html) or [start the React editor](docs/integration.md#try-the-react-editor-on-dev) from the generated folder. [Integrate the browser module](ports/web/README.md#install-with-npm) with your own artwork.

### Start a desktop app

For **0.3.0**, [run the slider](docs/integration.md#run-the-development-slider) or [install into your existing app](docs/integration.md#integrate-03-into-a-rust-app). Check the version in the app directory with `cargo tree -p glassloom --depth 0`. Look for `glassloom v0.3.0` under `vendor/glassloom`.

[Workspace setup](docs/integration.md#use-a-cargo-workspace) · [Changes for existing apps](docs/integration.md#what-changed-for-existing-apps) · [Rust API examples](crates/glassloom/tests/api_0_3.rs)

<details>
<summary>Using the published crate from crates.io</summary>

[Glassloom on crates.io](https://crates.io/crates/glassloom) installs the renderer for your desktop. Check the [platform prerequisites](docs/integration.md#start-a-standalone-app) and create a Rust app.

```sh
cargo new glass-player
cd glass-player
cargo add glassloom
```

Replace `src/main.rs` with the [standalone slider](https://glassloom.cloakyard.com/source/registry-slider.rs.txt) and run `cargo run`. Focus **Glass strength** and press Right. The value should move from 50% to 55%.

Windows starts with opaque controls. To try experimental D3D11 glass, close the app and run these commands in the same directory.

```sh
cargo add glassloom --features windows-glass
cargo run
```

For an existing app, run the same `cargo add` command in the package that owns the window. Use the startup code from the example for your installed release.

[Published Rust API](https://docs.rs/glassloom/latest/glassloom/)

</details>

### Try it in a browser

[Move a lens over a glass panel](https://glassloom.cloakyard.com/showcase/interaction/) or [check GPU support](https://glassloom.cloakyard.com/check-gpu/). To try 0.3.0 locally, [serve the development Web package](docs/integration.md#run-the-packaged-slider) or [build from source](docs/integration.md#build-and-serve-the-slider) with Node.js LTS. The Web preview runs without Rust.

## Development

For a standalone app, follow the [desktop starter](docs/integration.md#run-the-development-slider) or [Web build](docs/integration.md#get-the-development-web-package) on `dev`. Each guide uses a small checkout. On Mac, [compare tab motion with SwiftUI](docs/integration.md#compare-tab-motion-on-mac) or [test an installed development package](docs/integration.md#check-the-development-packages-on-mac).

To build the full workspace or run the showcase, use a full checkout. To expand a sparse checkout, run `git sparse-checkout disable` from the repository root.

Install [the desktop prerequisites](docs/integration.md#macos-setup) and prepare the pinned renderer after cloning or updating. Run `./scripts/prepare` on macOS, `GLASS_PYTHON=python sh scripts/prepare` in Git Bash on Windows or `./scripts/prepare-linux` on Linux.

```sh
# macOS or Windows
cargo run --locked -p glassloom-probe

# Linux
cargo test --locked --manifest-path ports/linux/Cargo.toml --tests
```

### Windows touchscreen example

In Git Bash with MSVC and the Windows SDK installed, run `python scripts/install --platform windows --starter touch-targets ../glassloom-touch`. From the new app directory, compare `cargo run` with `cargo run --locked --features windows-glass`. Both builds use the same input path.

### Showcase

Use the latest Node.js LTS and npm. To reproduce CI locally, match [the Node version](site/.node-version) and the `packageManager` entry in [site/package.json](site/package.json).

```sh
npm --prefix site ci
npm --prefix site run dev
```

Open [Glass calibration](http://localhost:4321/showcase/calibration/) on the local server. Try **Regular** over the contour map, switch on **Show difference ×4** and move **Refraction**. Swap to **Tonal steps** to check the same edits on an independent backdrop.

<details>
<summary>Component evidence and release checks</summary>

[Browse the Glassloom 0.3 controls](docs/controls.md) · [How shared controls work](docs/control-architecture.md)

<!-- progress:start -->
**[SwiftUI component parity](docs/components.md)** · 132 of 134 verified on all 4 platforms. 2 partial and 0 planned.

5 of 536 component–platform pairs still need verification (0.9% pending). 536 have evidence (100.0%), including 5 partial and 531 verified comparisons.

**1.0 must-haves** · 45 of 45 components verified on all 4 platforms. 180/180 pairs have evidence (100.0%). 0 pairs still need verification.

[5 of 34 release checks remain open](docs/roadmap.md#release-milestones). These checks cover different amounts of work and overlap with component testing.
<!-- progress:end -->

</details>

## Design and assets

The [editable Icon Composer project](artwork/Glassloom.icon) bends red, green and blue strands through a glass lens. Download the [light circle](artwork/Glassloom-circle.png), [dark circle](artwork/Glassloom-circle-dark.png) or [rounded square](artwork/Glassloom-square.png). The [artwork guide](site/DESIGN.md#product-mark-and-link-previews) explains how to generate the web icons and link preview from the Icon Composer exports.

The [Orbit artwork and credits](artwork/film/README.md) cover the offline player and the archived films.

## Project structure

| Path | Contents |
| --- | --- |
| [crates/glassloom](crates/glassloom) | Rust controls, material API, examples and consumer tests |
| [src](src) and [reference](reference) | GPUI fixture, SwiftUI and AppKit references |
| [patches](patches) and [shaders](shaders) | Renderer changes and glass shaders |
| [ports](ports) | Linux, Windows and Web integrations |
| [scripts](scripts) | Build tools, live checks and [on-demand comparisons](docs/integration.md#recheck-the-archived-comparisons) |
| [site](site) and [artwork](artwork) | Astro showcase, artwork and film |
| [docs](docs) and [release](release) | Integration guide, research, roadmap and release records |

## Deployment and releases

[Release notes](https://github.com/cloakyard/glassloom/releases) · [Changelog](CHANGELOG.md) · [0.3 stability plan](docs/roadmap.md#glassloom-03) · [Roadmap](docs/roadmap.md)

Run `npm --prefix site run verify` to build the site and check the Worker without deploying. The Worker handles video seeking. Rust releases use the [candidate workflow](.github/workflows/release-candidate.yml) to test the reviewed package archives.

## Contributing

For a small checkout, run `git clone --depth 1 --branch dev https://github.com/cloakyard/glassloom.git`. Build and test from the source tree with [these instructions](docs/integration.md#recheck-the-archived-comparisons). Historical captures stay in their original revision.

Target [dev](https://github.com/cloakyard/glassloom/tree/dev). Record user-facing changes in the unreleased section of the [changelog](CHANGELOG.md). For rendering changes, summarize the reference, measured change, OS and renderer in the pull request. Keep captures and temporary packages local and delete them after review. For controls, include the input sequence and expected focus or selection. [Measurement guide](docs/integration.md#compare-a-change-against-swiftui) · [Contributor skill](.agents/skills/build-glassloom/SKILL.md)

## License

Glassloom is available under the [MIT license](LICENSE). Modified GPUI sources retain Apache-2.0. [Third-party notices](THIRD_PARTY.md)
