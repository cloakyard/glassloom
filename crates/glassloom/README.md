# Glassloom

Liquid Glass surfaces and controls for native Rust applications built with GPUI. Choose Clear, Regular or Frosted, or set a strength between them.

## Add Glassloom to your app

```sh
cargo add glassloom@0.1.0
```

Import the controls and renderer together with `use glassloom::{GlassSlider, gpui};`. Cargo selects the renderer for the target. macOS uses Metal. Linux uses wgpu with X11 or Wayland and exposes `glassloom::gpui_linux` for startup. Windows uses opaque surfaces by default. To enable D3D11 glass, run `cargo add glassloom@0.1.0 --features windows-glass`.

The [first-app guide](https://glassloom.cloakyard.com/docs/start-a-standalone-app/) includes platform prerequisites and a runnable slider. The crate also includes that example as `examples/slider.rs`. [Documentation](https://glassloom.cloakyard.com/docs/) · [SwiftUI comparisons](https://glassloom.cloakyard.com/showcase/studies/) · [Source](https://github.com/cloakyard/glassloom)

Glassloom is MIT licensed. The modified GPUI renderer packages retain their Apache-2.0 licenses.
