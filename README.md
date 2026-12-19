# Glassloom

**Liquid Glass for Rust apps.**

[Website](https://glassloom.cloakyard.com/) · [Get started](#getting-started) · [Changelog](CHANGELOG.md) · [Support](https://ko-fi.com/sumitsahoo21)

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-yellow.svg" alt="MIT license"></a>
  <img src="https://img.shields.io/badge/platform-macOS%20%7C%20Windows%20%7C%20Linux%20%7C%20Web-blue" alt="macOS, Windows, Linux and Web">
  <a href="release/0.2.0/README.md"><img src="https://img.shields.io/badge/preview-0.2.0-blue" alt="Glassloom 0.2.0 preview"></a>
</p>

<p align="center">
  <a href="https://glassloom.cloakyard.com/#film">
    <img src="site/public/media/glassloom-0.2-poster.webp" alt="Watch Orbit play First Light beside a sunlit tent, with the forest visible through the glass controls." width="800" height="450">
  </a>
</p>

## Overview

Glassloom is a Rust UI library for GPUI. A glass surface samples the content behind it as you scroll or drag. Lines bend at the rim, the backdrop softens, and the text and controls above it stay sharp.

**0.2.0 developer preview** adds shared appearance profiles, adaptive toolbars and tables. The separate [Web preview](ports/web/README.md) lets you tune a material in the browser and bring the same settings into a desktop app. [Upgrade guide](docs/integration.md#upgrade-to-02) · [Verification and limits](release/0.2.0/verification.md)

[Watch the 44-second film](https://glassloom.cloakyard.com/#film) · [18-second vertical cut](https://github.com/cloakyard/glassloom/raw/refs/heads/dev/artwork/film/vertical.mp4) · [Compare materials](https://glassloom.cloakyard.com/#compare) · [Documentation](https://glassloom.cloakyard.com/docs/)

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

Each number is the mean absolute difference per RGB channel out of 255. Lower is closer to SwiftUI. The interior excludes the foreground label and rim. Across [16 scroll positions](evidence/interaction/scroll-glass/regular-rim/results.json) the average Regular rim error fell from 21.53 to 13.02. Results vary with geometry, appearance and content. Frosted is a custom composition.

[Tune the same capsule in a browser](ports/web/README.md#tune-a-shared-glass-profile). Compare the pixels from WebGPU or WebGL 2 with SwiftUI, isolate the rim and take both appearance profiles into a Rust app.

### What does a glass toolbar cost?

In a [Metal test on an M2 Max](docs/research.md#metal-frame-times) I moved a photograph behind 24 buttons. Giving each row of eight buttons one shared surface reduced p95 GPU time by **64%**. Each button kept its own action and hit area. Sharing changes how the glass blends at the edges.

| 4K drawable, 120 Hz requested | GPU time at p95 | Update to screen at p95 |
| --- | ---: | ---: |
| 24 individual surfaces | 6.52 ms | 40.44 ms |
| 3 shared rows | 2.35 ms | 40.53 ms |

Both layouts delivered 120 distinct updates per second. Sharing reduced GPU work, but update-to-screen latency stayed near 40 ms. Each ran once on the built-in display, which clipped the outer edges of the 4K window. [See all 32 measurements](evidence/performance/metal/results.json) · [Build a shared toolbar](crates/glassloom/README.md#give-three-buttons-one-surface)

On the Web, [reuse the backdrop](ports/web/README.md#reuse-an-unchanged-backdrop) while a lens moves. In a [Chromium software GPU replay](evidence/web/consumer.json), eight 4 px moves took **4 WebGPU filter passes instead of 32**. Keeping two foreground images stable across eight backdrop resizes cut uploads from 24 to 8. All 108 frames on each of WebGPU and WebGL 2 matched a full repaint. [Try the moving lens](https://glassloom.cloakyard.com/showcase/interaction/).

### Platform support

| Platform | Rendering | What has been checked |
| --- | --- | --- |
| [macOS](docs/integration.md#prepare-the-macos-metal-preview) | Metal | Live windows, matched SwiftUI captures, motion and input |
| [Windows](docs/integration.md#try-windows-d3d11) | Opaque by default, opt in to D3D11 with `windows-glass` | WARP software rendering, keyboard, touch injection and UI Automation |
| [Linux](docs/integration.md#use-the-linux-wgpu-port) | Experimental wgpu on X11 and Wayland | Mesa software Vulkan, desktop scaling and AT-SPI |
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

**0.2.0 is awaiting publication on crates.io.** Use the source starter below or [try the browser build](#try-it-in-a-browser).

### Try the 0.2 candidate

Start with the [macOS](docs/integration.md#macos-setup), [Windows](docs/integration.md#windows-setup) or [Linux](docs/integration.md#linux-setup) prerequisites. You’ll need Rust, Git, Python 3.11 or newer, curl and tar. This checkout skips the capture archives.

```sh
git clone --depth 1 --branch dev --filter=blob:none --sparse https://github.com/cloakyard/glassloom.git
cd glassloom
git sparse-checkout set crates/glassloom licenses patches ports/linux ports/windows/renderer scripts shaders
```

From the checkout root, create the app in a new sibling directory. On Windows, use `python` in Git Bash in place of `python3`.

```sh
python3 scripts/install ../glassloom-02
cd ../glassloom-02
cargo run
```

Focus **Glass strength** and press Right. The readout should change from 50% to 55%. On Windows, close the window and run `cargo run --locked --features windows-glass` to enable D3D11. [Make your first edit](docs/integration.md#make-your-first-edit) · [Release notes](release/0.2.0/README.md)

### Add to an existing app

[Install the library locally](docs/integration.md#try-02-in-an-existing-app). Import GPUI through `glassloom::gpui` to share types with the controls. [Upgrade to 0.2](docs/integration.md#upgrade-to-02) · [Cargo setup after publication](docs/integration.md#install-from-cratesio)

### Try it in a browser

[Move a lens over a glass panel](https://glassloom.cloakyard.com/showcase/interaction/) or [check GPU support](https://glassloom.cloakyard.com/check-gpu/). To run locally, [download and serve the Web ZIP](release/0.2.0/README.md#try-the-candidate) or [build from source](docs/integration.md#run-the-web-preview) with Node.js 24. The Web preview runs without Rust.

## Development

Use a full checkout for development and the showcase. If you used the sparse checkout above, run `git sparse-checkout disable` from the repository root first.

Prepare the pinned renderer after cloning or updating. Run `./scripts/prepare` on macOS, `GLASS_PYTHON=python sh scripts/prepare` in Git Bash on Windows or `./scripts/prepare-linux` on Linux.

```sh
# macOS or Windows
cargo run --locked -p glassloom-probe

# Linux
cargo test --locked --manifest-path ports/linux/Cargo.toml --tests
```

### Windows touchscreen example

In Git Bash with MSVC and the Windows SDK installed, run `python scripts/install --platform windows ../glassloom-touch`. From the new app directory, compare `cargo run` with `cargo run --features windows-glass`. Both builds use the same input path.

### Showcase

Use Node.js 22.23.4 or newer and npm.

```sh
npm --prefix site ci
npm --prefix site run dev
```

Open [Glass calibration](http://localhost:4321/showcase/calibration/) on the local server. Try **Regular** over the contour map, switch on **Show difference ×4** and move **Refraction**. Swap to **Tonal steps** to check the same edits on an independent backdrop.

<details>
<summary>Component evidence and release checks</summary>

<!-- progress:start -->
**[SwiftUI component parity](docs/components.md)** · 0 of 134 verified on all 4 platforms. 134 partial and 0 planned.

536 of 536 component–platform pairs still need verification (100.0% pending). 536 have evidence (100.0%), including 536 partial and 0 verified comparisons.

**1.0 must-haves** · 0 of 45 components verified on all 4 platforms. 180/180 pairs have evidence (100.0%). 180 pairs still need verification.

[8 of 34 release checks remain open](docs/roadmap.md#release-milestones). These checks cover different amounts of work and overlap with component testing.
<!-- progress:end -->

</details>

## Design and assets

The [circular logo](artwork/contour-circle.png) and [rounded rectangular logo](artwork/contour.png) use the [showcase](site/DESIGN.md) hero’s contour map. The [film sources](artwork/film/README.md) include the animated album artwork, player choreography, comparison inputs, music credits and rebuild instructions.

## Project structure

| Path | Contents |
| --- | --- |
| [crates/glassloom](crates/glassloom) | Rust controls, material API, examples and consumer tests |
| [src](src) and [reference](reference) | GPUI fixture, SwiftUI and AppKit references |
| [patches](patches) and [shaders](shaders) | Renderer changes and glass shaders |
| [ports](ports) | Linux, Windows and Web integrations |
| [scripts](scripts) and [evidence](evidence) | Build tools, recorded comparisons and measurements |
| [site](site) and [artwork](artwork) | Astro showcase, artwork and film |
| [docs](docs) and [release](release) | Integration guide, research, roadmap and release records |

## Deployment and releases

[0.2.0 candidate](release/0.2.0/README.md) · [Changelog](CHANGELOG.md) · [Roadmap](docs/roadmap.md)

Run `npm --prefix site run verify` to build the site and check the Worker without deploying. The Worker handles video seeking. Rust releases use the [candidate workflow](.github/workflows/release-candidate.yml) to test the reviewed package archives.

## Contributing

Target [dev](https://github.com/cloakyard/glassloom/tree/dev). Record user-facing changes in the unreleased section of the [changelog](CHANGELOG.md). For rendering changes, include the reference, before and after captures, measurements, OS and renderer. For controls, include the input sequence and expected focus or selection. [Measurement guide](docs/integration.md#compare-a-change-against-swiftui) · [Contributor skill](.agents/skills/build-glassloom/SKILL.md)

## License

Glassloom is available under the [MIT license](LICENSE). Modified GPUI sources retain Apache-2.0. [Third-party notices](THIRD_PARTY.md)
