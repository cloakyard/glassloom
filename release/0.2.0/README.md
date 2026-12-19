# Glassloom 0.2.0

**Developer preview · 19 December 2026.** [Changelog](../../CHANGELOG.md) · [Watch Orbit](https://glassloom.cloakyard.com/#film) · [Compare with SwiftUI](https://glassloom.cloakyard.com/#compare) · [Verification](verification.md)

## What’s new

- **Glass fidelity.** On the 2× light contour chart, [Regular glass rim error](../../docs/research.md#regular-capsule-calibration) fell from 20.60 to 16.02 per channel out of 255. The interior averaged 6.37.
- **Rendering.** Metal and D3D11 copy smaller backdrop regions. A [1080p Metal replay](../../docs/research.md#sampling-only-the-required-levels) copied 64.4% fewer pixels for two Clear controls at 2×. Linux [reuses material buffers](../../docs/research.md#linux-material-reuse). Unchanged frames uploaded no material data.
- **Controls.** [Adaptive toolbars](../../docs/integration.md#adapt-a-toolbar-to-available-width) move actions into overflow. [Tables](../../docs/integration.md#build-a-table) support sorting, selection ranges, row moves and persistent column layouts. [Touch targets](../../docs/integration.md#size-controls-for-touch) can grow independently of the painted surface.
- **Web.** The separate [browser module](../../ports/web/README.md) supports WebGPU, WebGL 2 and opaque controls. [Move a lens](https://glassloom.cloakyard.com/showcase/interaction/) over a stationary panel to see the shared backdrop in use.

## Desktop

Install [Glassloom 0.2.0](https://crates.io/crates/glassloom/0.2.0) in a Rust app on macOS, Windows or Linux.

```sh
cargo new glass-player
cd glass-player
cargo add glassloom@0.2.0
```

Replace `src/main.rs` with [slider.rs](slider.rs) and run `cargo run`. Press Tab to focus **Glass strength** and Right to change 50% to 55%. Windows starts opaque. For experimental D3D11 glass, close the app and run `cargo add glassloom@0.2.0 --features windows-glass`, then `cargo run`.

[Desktop prerequisites](../../docs/integration.md#start-a-standalone-app) · [Rust API](https://docs.rs/glassloom/0.2.0/glassloom/) · [Build from source](../../docs/integration.md#try-glassloom-02)

## Web

Download [Glassloom-Web-0.2.0.zip](https://github.com/cloakyard/glassloom/releases/download/v0.2.0/Glassloom-Web-0.2.0.zip) and extract it. Run this command from the folder containing `glassloom-web`. On Windows use `py -3` in place of `python3`.

```sh
python3 -m http.server 8080 --bind 127.0.0.1 --directory glassloom-web
```

Open [Volume](http://127.0.0.1:8080/) on the same computer and choose **Try the glass fader**. For a phone, [serve the folder over HTTPS](https://glassloom.cloakyard.com/docs/run-the-web-preview/). [Web ZIP checksum](WEB-SHA256SUMS)

## Upgrade an existing app

Set `glassloom = "0.2.0"`, preserving `windows-glass` for D3D11. Use `glassloom::gpui` and, on Linux, `glassloom::gpui_linux` as in the [packaged slider](slider.rs).

Read the [upgrade checklist](../../docs/integration.md#upgrade-to-02) if you implement an HTTP client, persist split view widths or depend on wgpu directly.

## Reproduce the release checks

From a full checkout of `v0.2.0`, use Python 3.11 or newer to verify the downloadable crates against [the reviewed hashes](SHA256SUMS).

```sh
python3 scripts/registry_status.py --require-published
```

See [verification and limits](verification.md) for desktop and browser checks. The [release workflow](../README.md) covers packaging, upload recovery and testing a clean install.
