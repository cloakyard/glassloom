# Glassloom

Liquid Glass surfaces and controls for Rust apps built with GPUI. A shared renderer samples content behind a control as it moves. Compare [Clear and Regular with SwiftUI](https://glassloom.cloakyard.com/showcase/studies/) and tune the appearance of your app with `GlassProfiles`.

## Getting started

For the 0.2.0 release, use one dependency and import the renderer from the same crate.

```toml
[dependencies]
glassloom = "0.2.0"
```

```rust
use glassloom::{GlassMaterial, GlassSurface, gpui::px};

let surface = GlassSurface::new(GlassMaterial::Regular, px(20.));
```

Copy the packaged `examples/slider.rs` to `src/main.rs` for a complete window. See the [platform prerequisites](https://glassloom.cloakyard.com/docs/start-a-standalone-app/) and [documentation](https://glassloom.cloakyard.com/docs/).

## Platform support

- macOS uses Metal. The reference captures use native SwiftUI on macOS 26.
- Windows starts with opaque surfaces. Enable the experimental `windows-glass` feature for Direct3D 11.
- Linux uses wgpu on X11 and Wayland. Start the application with the re-exported `glassloom::gpui_linux` platform.
- The [Web prototype](https://github.com/cloakyard/glassloom/tree/dev/ports/web) ships separately. It supports WebGPU, WebGL 2 and an opaque fallback.

The Windows and Linux renderers have software GPU comparisons. Test on your target hardware before shipping. The [project roadmap](https://glassloom.cloakyard.com/roadmap/) tracks remaining visual, accessibility and performance work.

Glassloom is MIT licensed. The modified GPUI renderer packages retain their Apache-2.0 licenses.
