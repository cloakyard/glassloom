# Glassloom

Liquid Glass controls for Rust apps built with GPUI. Scroll a photograph behind a toolbar and the image bends at the rim while the labels stay sharp.

[![Orbit playing Afterglow with glass controls over a lake at sunset. Watch the Glassloom film.](https://raw.githubusercontent.com/cloakyard/glassloom/8353a523428e544a99e9b8ce9f803472b67d5600/site/public/media/glassloom-0.2-poster.webp)](https://glassloom.cloakyard.com/showcase/preview/)

[Watch the 44-second film](https://glassloom.cloakyard.com/showcase/preview/) · [Compare with SwiftUI](https://glassloom.cloakyard.com/showcase/studies/) · [Rust guide](https://glassloom.cloakyard.com/docs/)

## Run your first window

For the 0.2 release, check the [platform prerequisites](https://glassloom.cloakyard.com/docs/start-a-standalone-app/) and add one dependency.

```sh
cargo new glass-player
cd glass-player
cargo add glassloom@0.2
```

Copy the [standalone slider](https://github.com/cloakyard/glassloom/blob/8353a523428e544a99e9b8ce9f803472b67d5600/release/0.2.0/slider.rs) into `src/main.rs` and run `cargo run`. The same source ships as `examples/slider.rs` in the crate. Import GPUI through `glassloom::gpui` to keep the window and element types compatible.

## Give three buttons one surface

Add this group as a child of a GPUI view. Each button has its own action, focus and hit area.

```rust
use glassloom::{GlassButton, GlassToolbarGroup, gpui::px};

let controls = GlassToolbarGroup::new("player", px(72.))
    .gap(px(4.))
    .spacing(px(40.))
    .strength(0.13)
    .button(GlassButton::new("back", "Back", |_, _| println!("Back")))
    .button(GlassButton::new("play", "Play", |_, _| println!("Play")))
    .button(GlassButton::new("next", "Next", |_, _| println!("Next")));
```

Change `gap` to move the buttons and `spacing` to adjust how far their edges blend. Set `strength` to 0 for Clear, 0.5 for Regular or 1 for Frosted. Use `GlassProfiles` to tune the whole app.

In a [Metal test on an M2 Max](https://github.com/cloakyard/glassloom/blob/6535d6280a91819d8d3dacf3ba183a15a68615d2/docs/research.md#metal-frame-times), sharing three rows of eight buttons cut p95 GPU time from **6.52 ms to 2.35 ms** versus 24 individual surfaces. The test used a 4K drawable and requested 120 Hz. Update-to-screen latency stayed around 40 ms at p95.

## Platform support

- **macOS** uses Metal. The [material studies](https://glassloom.cloakyard.com/showcase/studies/) compare the renderer with native SwiftUI.
- **Windows** starts opaque. Enable the experimental `windows-glass` feature for Direct3D 11.
- **Linux** uses experimental wgpu on X11 and Wayland. Start the application with `glassloom::gpui_linux` as shown in the slider example.
- **Web** ships as a [separate prototype](https://github.com/cloakyard/glassloom/tree/dev/ports/web). The Orbit music player in the film uses the shared glass shader. The prototype supports WebGPU, WebGL 2 and opaque fallbacks.

Windows and Linux comparisons use software GPUs. Check the [roadmap](https://glassloom.cloakyard.com/roadmap/) for hardware, input and accessibility coverage.

Glassloom is MIT licensed. The modified GPUI renderer packages retain their Apache-2.0 licenses.
