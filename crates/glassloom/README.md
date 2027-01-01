# Glassloom

Liquid Glass controls for Rust apps built with GPUI. Scroll a photograph behind a toolbar and the image bends at the rim while the labels stay sharp.

[![Orbit playing First Light. The forest shows through the glass player beside a sunlit tent on the album cover.](https://raw.githubusercontent.com/cloakyard/glassloom/fa6e077828a1d764550f49f6f5a71649c0c36bf5/site/public/media/glassloom-0.2-poster.webp)](https://glassloom.cloakyard.com/showcase/preview/)

[Watch the 44-second film](https://glassloom.cloakyard.com/showcase/preview/) · [Compare with SwiftUI](https://glassloom.cloakyard.com/showcase/studies/) · [Rust guide](https://glassloom.cloakyard.com/docs/)

## Run your first window

Check the [platform prerequisites](https://glassloom.cloakyard.com/docs/start-a-standalone-app/). Release checks use stable Rust. Run `rustup update stable` to refresh an existing installation. Create a binary crate and add Glassloom as its only dependency.

```sh
cargo new glass-player
cd glass-player
cargo add glassloom
```

Replace `src/main.rs` with the [standalone slider](https://glassloom.cloakyard.com/source/registry-slider.rs.txt) and run `cargo run`. For the example matching your installed version, see `examples/slider.rs` in the crate. Press Tab to focus **Glass strength**, then press Right. The value should move from 50% to 55%. Drag the slider and watch the orange stripe behind the capsule.

**Windows** starts with opaque controls. To try experimental Direct3D 11 glass, close the window and run these commands in the app directory.

```sh
cargo add glassloom --features windows-glass
cargo run
```

Import GPUI through `glassloom::gpui` to keep the window and element types compatible. Start your app with `glassloom::gpui_platform::application()` on all three desktops. Cargo selects the platform renderer.

## Explore the 0.3 examples

The 0.3 package includes 14 runnable examples. From a directory with the extracted package, run `cargo run --example tab_search` to drag between albums and search in Estuary, `cargo run --example library` to edit settings across windows or `cargo run --example glass_studio` to drag a lens over a photograph. On Windows append `--features windows-glass` to try the experimental renderer. The examples use the same platform setup as the slider.

For an existing app, copy the example entry point and its matching subdirectory from `examples/`. Keep the `fieldwork/` photographs beside the source for `tab_search`, `glass_studio`, `fieldwork`, `lightbox` and `aperture`. Keep `aperture/symbols.rs` and `aperture/prism.jpg` with Aperture. Those five apps also need `cargo add image@0.25 --no-default-features --features jpeg`. If you copy Library or Lightbox, run `cargo add --rename gpui glassloom-gpui@=0.3.0` for the action derive. Lightbox also needs `cargo add async-channel@2.5`.

## Put glass behind a label

Place the surface first in a sized, relative container. The label stays sharp as the material samples the content behind it. Pass the current window on each render so the foreground follows the appearance.

```rust
use glassloom::{GlassSurface, gpui::{Window, div, prelude::*, px}};

fn now_playing(window: &Window, strength: f32) -> impl IntoElement {
    let (glass, color) = GlassSurface::at_strength(strength, px(22.))
        .with_adaptive_foreground(window);
    div()
        .relative()
        .w(px(220.))
        .h(px(44.))
        .flex()
        .items_center()
        .justify_center()
        .text_color(color)
        .child(glass)
        .child("First Light")
}
```

Try 0 for Clear, 0.5 for Regular and 1 for Frosted. Use `GlassProfiles` to tune the whole app.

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

Change `gap` to move the buttons and `spacing` to adjust how far their edges blend.

In a [Metal test on an M2 Max](https://github.com/cloakyard/glassloom/blob/6535d6280a91819d8d3dacf3ba183a15a68615d2/docs/research.md#metal-frame-times), sharing three rows of eight buttons cut p95 GPU time from **6.52 ms to 2.35 ms** versus 24 individual surfaces. The test used a 4K drawable and requested 120 Hz. Update-to-screen latency stayed around 40 ms at p95.

## Platform support

- **macOS** uses Metal. The [material studies](https://glassloom.cloakyard.com/showcase/studies/) compare the renderer with native SwiftUI.
- **Windows** starts opaque. Enable the experimental `windows-glass` feature for Direct3D 11.
- **Linux** uses experimental wgpu on X11 and Wayland. Use the same startup code as on macOS and Windows.
- **Web** ships as a [separate prototype](https://github.com/cloakyard/glassloom/tree/dev/ports/web). The Orbit music player in the film uses the shared glass shader. The prototype supports WebGPU, WebGL 2 and opaque fallbacks.

Windows and Linux comparisons use software GPUs. Check the [roadmap](https://glassloom.cloakyard.com/roadmap/) for hardware, input and accessibility coverage.

Glassloom is MIT licensed. The modified GPUI renderer packages retain their Apache-2.0 licenses.
